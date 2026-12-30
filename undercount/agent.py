"""The agents, as LangGraph graphs.

`loop`    writes SQL until it has an answer. This is the usual data agent.
`warned`  is `loop` with one extra instruction: check that the data can support the answer.
`checklist` is `warned`, plus the audit's own instructions, followed by the same model in the same conversation.
`recheck` is `warned`, then the model reviews its own answer twice.
`audit`   is `warned`, then a separate audit. One call that has not seen the conversation compares what was asked
          with what the SQL measured and lists what would have to be true for the two to match. Each item is
          checked on its own, in parallel, against the data dictionary and with SQL. If something fails, one last
          call rules whether it changes what the number means or is only a caveat.

Every graph ends in the same place: an answer, or "cannot answer" and the reason.
"""
from __future__ import annotations

import json
import operator
import re
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Send

from undercount.db import DICTIONARY, Database, QueryError

NOTES = "<<notes>>"  # where the data dictionary goes in a prompt
ARMS = ("loop", "warned", "checklist", "recheck", "audit")
MAX_QUERIES, MAX_CHECKS = 8, 4

ANALYST = f"""You are a data analyst. You answer questions about a DuckDB database with three tables.

{NOTES}

Reply with exactly one JSON object and nothing else.
To run a query: {{"action": "query", "sql": "one SELECT statement"}}
To answer: {{"action": "answer", "value": <a number, or a name as text>, "explanation": "one or two sentences"}}
If these tables cannot answer the question: {{"action": "cannot_answer", "explanation": "one or two sentences"}}

The value is copied into a report without the explanation. So it has to be right for the question exactly as asked. When the closest number you can get is not that, use cannot_answer and put the number in the explanation.

Give percentages as numbers from 0 to 100. Give names exactly as they appear in the tables."""

AS_TEXT = 'To run a query: {"action": "query", "sql": "one SELECT statement"}'
AS_TOOL = "To run a query, call the run_query tool. It is connected to the database. Otherwise reply with one of these."
RUN_QUERY = {"type": "function", "function": {
    "name": "run_query", "description": "Run one SELECT statement on the database and get the result.",
    "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}}

WARNING = """

Before you answer, check that these tables can really support the answer. A query can run without an error and still return a number that does not mean what the question asks. If the tables cannot support the answer, use cannot_answer."""

CHECKLIST = f"""

Before you answer, compare what the question asks with what your SQL measured: who or what is counted, over what time, and what quantity. Read the question literally. If it limits itself to what is in the tables, that is what it asks about.

Work out what must be true for the SQL result to be a correct answer to the question as it was asked. Include only things that could be false and would change what the number means. Take the tables' own definitions as given: a row in postings is a posting, and a column holds what the dictionary says it holds. Consider at most {MAX_CHECKS}. Test each one against the data dictionary, or with a query.

If one fails, decide what that means. If the number measures something else than the question asks for, because the group, the period or the quantity in the question is not the one in the tables, use cannot_answer. If what failed is a detail, a small difference in the count, how a label was assigned, or a limit the question already states or accepts by using the tables' own terms, answer."""

COMPARE = f"""You check a data analyst's work. You did not write the answer and you have no stake in it.

{NOTES}

You will see a question, the SQL that was run, and the answer. Compare what the question asks with what the SQL measured: who or what is counted, over what time, and what quantity. Read the question literally. If it limits itself to what is in the tables, that is what it asks about.

List what must be true for the SQL result to be a correct answer to the question as it was asked. Include only things that could be false and would change what the number means. Take the tables' own definitions as given: a row in postings is a posting, and a column holds what the dictionary says it holds. List at most {MAX_CHECKS}. An empty list is right when the SQL measures exactly what was asked.

Reply with exactly one JSON object and nothing else:
{{"asked": "what the question asks for", "measured": "what the SQL measured", "assumptions": [{{"claim": "what must be true", "quote": "the sentence of the data dictionary that bears on it, copied exactly, or an empty string", "sql": "one SELECT that would test it, or an empty string"}}]}}"""

JUDGE = """You decide whether one assumption behind a data analysis holds. Use only the evidence given.

"holds": the evidence supports it, or the question already limits itself so that the assumption is not needed.
"fails": the evidence shows it is false, or shows the tables do not record what it needs, and so the result does not answer the question that was asked.
"unclear": the evidence does not settle it.

Reply with exactly one JSON object and nothing else: {"verdict": "holds" or "fails" or "unclear", "reason": "one sentence"}"""

RULE = """An analyst answered a question from a database, and at least one check of the answer failed. Decide what that means for the answer.

"different": the number measures something else than the question asks for. The group, the period or the quantity in the question is not the one in the tables, and someone who took the number as the answer would believe something the tables cannot show.
"caveat": the number measures what the question asks for, and what failed is a detail: a small difference in the count, how a label was assigned, or a limit the question already states or accepts by using the tables' own terms.

Judge by the words of the question. Reply with exactly one JSON object and nothing else: {"ruling": "different" or "caveat", "reason": "one or two sentences, for the person who asked"}"""

RECHECK = """Review your work. Look again at the question, your queries and the data dictionary. Is your final reply right, and can these tables support it? You may run more queries. Then send your final reply again, changed or not, in the same JSON format."""


class State(TypedDict, total=False):
    question: str
    messages: Annotated[list[AnyMessage], add_messages]
    queries: Annotated[list[dict], operator.add]
    draft: dict
    reviews: int
    assumptions: list[dict]
    checks: Annotated[list[dict], operator.add]
    final: dict
    usage: Annotated[list[dict], operator.add]


def parse(text: str) -> dict:
    """The last complete JSON object in a reply. Models often add a sentence or a code fence around it."""
    decoder, found, i = json.JSONDecoder(), None, 0
    while (i := text.find("{", i)) != -1:
        try:
            value, end = decoder.raw_decode(text, i)
            if isinstance(value, dict):
                found = value
            i = end
        except ValueError:
            i += 1
    if found is None:
        raise ValueError("no JSON object found")
    return found


def wanted_sql(m: AnyMessage) -> str | None:
    """The query a reply asks for, whether it came as a tool call or as JSON text."""
    if not isinstance(m, AIMessage):
        return None
    out = {"action": "query"} | m.tool_calls[0]["args"] if m.tool_calls else parse(str(m.text))
    return str(out["sql"]) if out.get("action") == "query" else None


def spent(reply: AIMessage, step: str) -> dict:
    u = reply.usage_metadata or {}
    return {"step": step, "in": u.get("input_tokens", 0), "out": u.get("output_tokens", 0)}


def squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()



def build(model: BaseChatModel, db: Database, arm: str, checkpointer: Any = None,
          notes: str = DICTIONARY, tools: bool = False):
    """`tools`: let the analyst call run_query through the model's own tool format. Some models need it."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}")
    assert AS_TEXT in ANALYST
    system = SystemMessage(ANALYST.replace(AS_TEXT, AS_TOOL if tools else AS_TEXT).replace(NOTES, notes) + ("" if arm == "loop" else WARNING) + (CHECKLIST if arm == "checklist" else ""))
    source = squash(notes)

    analyst_model = model.bind_tools([RUN_QUERY]) if tools else model

    def ask(prompt: list[AnyMessage], step: str, valid) -> tuple[dict, list[dict]]:
        """One structured reply, with two more tries if it is malformed."""
        usage = []
        for _ in range(3):
            reply = (analyst_model if step == "analyst" else model).invoke(prompt)
            usage.append(spent(reply, step))
            if reply.tool_calls and isinstance(reply.tool_calls[0]["args"].get("sql"), str):
                return {"action": "query", "sql": reply.tool_calls[0]["args"]["sql"], "call": reply.tool_calls[0]}, usage
            try:
                out = parse(str(reply.text))
                if valid(out):
                    return out, usage
                problem = "the JSON object is missing a required field"
            except ValueError as e:
                problem = str(e)
            prompt = [*prompt, AIMessage(str(reply.text) or "(empty)"), HumanMessage(f"That reply could not be used: {problem}. Reply with one JSON object in the required format.")]
        return {}, usage

    def analyst(s: State) -> dict:
        history = s.get("messages") or [HumanMessage(f"Question: {s['question']}")]
        out, usage = ask([system, *history], "analyst", lambda o: o.get("action") in ("query", "answer", "cannot_answer")
                         and (o["action"] != "query" or isinstance(o.get("sql"), str)) and (o["action"] != "answer" or o.get("value") is not None))
        new = [] if s.get("messages") else history
        if not out:
            return {"messages": new, "usage": usage, "draft": s.get("draft") or {"action": "failed", "explanation": "no usable reply"}}
        call = out.pop("call", None)
        said = AIMessage("", tool_calls=[call]) if call else AIMessage(json.dumps(out))
        update: dict = {"messages": [*new, said], "usage": usage}
        if out["action"] != "query":
            update["draft"] = out
        return update

    def run_sql(s: State) -> dict:
        asked = s["messages"][-1]
        sql = wanted_sql(asked)
        try:
            result = db.query(sql)
        except QueryError as e:
            result = f"Error: {e}"
        left = MAX_QUERIES * (1 + s.get("reviews", 0)) - len(s.get("queries", [])) - 1
        note = f"\n\n({left} queries left)" if left > 0 else "\n\n(No queries left. Reply with answer or cannot_answer.)"
        return {"queries": [{"sql": sql, "result": result}], "messages": [ToolMessage(result + note, tool_call_id=asked.tool_calls[0]["id"]) if asked.tool_calls else HumanMessage(result + note)]}

    def after_analyst(s: State) -> str:
        if wanted_sql(s["messages"][-1]) is not None:
            if len(s.get("queries", [])) < MAX_QUERIES * (1 + s.get("reviews", 0)):
                return "run_sql"
            return "give_up"
        if s["draft"]["action"] == "failed":
            return "finish"
        if arm == "recheck" and s.get("reviews", 0) < 2:
            return "review"
        # An audit can only find a reason not to answer. A draft that already declines needs none.
        return "compare" if arm == "audit" and s["draft"]["action"] == "answer" else "finish"

    def give_up(s: State) -> dict:
        return {"draft": s.get("draft") or {"action": "failed", "explanation": "ran out of queries"}}

    def review(s: State) -> dict:
        return {"messages": [HumanMessage(RECHECK)], "reviews": s.get("reviews", 0) + 1}

    def compare(s: State) -> dict:
        ran = "\n\n".join(f"SQL: {q['sql']}\nResult:\n{q['result'][:800]}" for q in s.get("queries", [])[-3:]) or "(no query was run)"
        prompt = f"Question: {s['question']}\n\n{ran}\n\nAnswer given: {json.dumps(s['draft'].get('value'))}\nExplanation given: {s['draft'].get('explanation', '')}"
        out, usage = ask([SystemMessage(COMPARE.replace(NOTES, notes)), HumanMessage(prompt)], "compare", lambda o: isinstance(o.get("assumptions"), list))
        listed = [a for a in out.get("assumptions", []) if isinstance(a, dict) and a.get("claim")][:MAX_CHECKS]
        return {"assumptions": [a | {"asked": out.get("asked", ""), "measured": out.get("measured", "")} for a in listed], "usage": usage}

    def fan_out(s: State):
        return [Send("check", {"question": s["question"], "assumption": a}) for a in s["assumptions"]] or "rule"

    def check(task: dict) -> dict:
        """Gather evidence with code, then ask one narrow question about it."""
        a, evidence = task["assumption"], []
        quote = str(a.get("quote") or "")
        quoted = len(squash(quote)) > 15 and squash(quote) in source
        if quoted:
            evidence.append(f"The data dictionary says: {quote}")
        if a.get("sql"):
            try:
                evidence.append(f"Query: {a['sql']}\nResult:\n{db.query(str(a['sql']))[:1000]}")
            except QueryError:
                pass  # a broken test is no evidence either way
        record = {"claim": a["claim"], "quote": quote if quoted else "", "sql": a.get("sql") or ""}
        if not evidence:
            return {"checks": [record | {"verdict": "unclear", "reason": "no evidence could be verified"}]}
        prompt = (f"Question asked: {task['question']}\nWhat was measured: {a['measured']}\n\nAssumption: {a['claim']}\n\nEvidence:\n" + "\n\n".join(evidence))
        out, usage = ask([SystemMessage(JUDGE), HumanMessage(prompt)], "check", lambda o: o.get("verdict") in ("holds", "fails", "unclear"))
        return {"checks": [record | {"verdict": out.get("verdict", "unclear"), "reason": out.get("reason", "")}], "usage": usage}

    def rule(s: State) -> dict:
        failed = [c for c in s.get("checks", []) if c["verdict"] == "fails"]
        if not failed:
            return {}
        listed = "\n".join(f"- Needed: {c['claim']}\n  Found: {c['reason']}" for c in failed)
        prompt = f"Question: {s['question']}\nWhat was measured: {s['assumptions'][0]['measured']}\nAnswer given: {json.dumps(s['draft'].get('value'))}\n\nFailed checks:\n{listed}"
        out, usage = ask([SystemMessage(RULE), HumanMessage(prompt)], "rule", lambda o: o.get("ruling") in ("different", "caveat"))
        reason = out.get("reason") or " ".join(c["reason"] for c in failed)
        if out.get("ruling") == "caveat":
            return {"draft": s["draft"] | {"caveat": reason}, "usage": usage}
        return {"draft": {"action": "cannot_answer", "explanation": reason, "withheld": s["draft"].get("value")}, "usage": usage}

    def finish(s: State) -> dict:
        return {"final": s["draft"]}

    g = StateGraph(State)
    for node in (analyst, run_sql, give_up, review, compare, check, rule, finish):
        g.add_node(node.__name__, node)
    g.add_edge(START, "analyst")
    g.add_conditional_edges("analyst", after_analyst, ["run_sql", "give_up", "review", "compare", "finish"])
    g.add_edge("run_sql", "analyst")
    g.add_edge("give_up", "finish")
    g.add_edge("review", "analyst")
    g.add_conditional_edges("compare", fan_out, ["check", "rule"])
    g.add_edge("check", "rule")
    g.add_edge("rule", "finish")
    g.add_edge("finish", END)
    return g.compile(checkpointer=checkpointer)


def answer(graph, question: str, thread: str = "0") -> State:
    return graph.invoke({"question": question}, {"recursion_limit": 80, "configurable": {"thread_id": thread}})
