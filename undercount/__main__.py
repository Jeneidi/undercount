"""Ask a question from the command line: python -m undercount "How many jobs did OpenAI post in June 2026?" """
from __future__ import annotations

import argparse
import sqlite3
import uuid
from pathlib import Path

from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver

from undercount.agent import ARMS, build
from undercount.db import ROOT, Database


def show(text) -> None:
    """Titles come from the web and replies from a model: keep control characters out of the terminal."""
    print("".join(c for c in str(text) if c.isprintable() or c == "\n"))


def main() -> None:
    a = argparse.ArgumentParser(prog="undercount")
    a.add_argument("question", nargs="?")
    a.add_argument("--model", default="gpt-oss-20b")
    a.add_argument("--base-url", default="http://127.0.0.1:8000/v1", help="any server with an OpenAI-style API, such as vLLM or Ollama")
    a.add_argument("--api-key", default="local")
    a.add_argument("--arm", default="audit", choices=ARMS)
    a.add_argument("--json-queries", action="store_true", help="for models without tool calling: queries as JSON text")
    a.add_argument("--resume", metavar="THREAD", help="carry on a run that was cut off")
    o = a.parse_args()
    if not o.question and not o.resume:
        a.error("give a question, or --resume THREAD")
    thread = o.resume or uuid.uuid4().hex[:8]
    store = Path(ROOT / "data/threads.sqlite")
    model = ChatOpenAI(model=o.model, base_url=o.base_url, api_key=o.api_key, temperature=0, max_tokens=8000, timeout=600, max_retries=3)
    with sqlite3.connect(store, check_same_thread=False) as con:
        graph = build(model, Database(), o.arm, SqliteSaver(con), tools=not o.json_queries)
        config = {"recursion_limit": 80, "configurable": {"thread_id": thread}}
        print(f"thread {thread}")
        for step in graph.stream(None if o.resume else {"question": o.question}, config, stream_mode="updates"):
            for node, update in step.items():
                for q in (update or {}).get("queries", []):
                    show(f"\nSQL  {q['sql']}\n{q['result'][:600]}")
                for c in (update or {}).get("checks", []):
                    show(f"\n{c['verdict'].upper():7} {c['claim']}\n        {c['reason']}")
        final = graph.get_state(config).values["final"]
    print()
    if final["action"] == "answer":
        show(f"ANSWER {final['value']} - {final.get('explanation', '')}")
        if final.get("caveat"):
            show(f"Keep in mind: {final['caveat']}")
    else:
        show(f"CANNOT ANSWER - {final.get('explanation', '')}")
        if final.get("withheld") is not None:
            print("The query returned", final["withheld"], "but that is not what was asked.")


if __name__ == "__main__":
    main()
