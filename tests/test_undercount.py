import json

import duckdb
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from bench.score import matches, summary
from undercount.agent import answer, build, parse
from undercount.db import Database, QueryError


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "t.duckdb"
    con = duckdb.connect(str(path))
    con.execute("create table postings as select i as posting_id, 'acme' as company from range(40) r(i)")
    con.execute("create table posting_skills (posting_id int, skill text); create table companies (company text); create table secret (x int)")
    con.close()
    return Database(path, timeout=1)


def fake(*replies):
    return GenericFakeChatModel(messages=iter(AIMessage(r if isinstance(r, str) else json.dumps(r)) for r in replies))


QUERY = {"action": "query", "sql": "select count(*) from postings"}
ANSWER = {"action": "answer", "value": 40, "explanation": "counted"}
QUOTE = "Postings that had closed before that day are not on the boards and are not in the tables."


def compare(*claims):
    return {"asked": "a", "measured": "b", "assumptions": list(claims)}


@pytest.mark.parametrize("sql", ["drop table postings", "select 1; select 2", "select * from secret", "select * from read_csv('/etc/hosts')",
                                 "copy postings to '/tmp/x.csv'", "attach '/tmp/x.db'", "select * from pragma_table_info('secret')", "select * from pragma_storage_info('secret')",
                                 "select * from query('select * from secret')", 'select * from "query_table"(\'secret\')', "set threads = 9", "not sql",
                                 "insert into postings values (1, 'x')", "select * from read_text/*x*/('/etc/hosts')",
                                 "select count(*) from range(1000000) a, range(1000000) b"])
def test_database_refuses(db, sql):
    with pytest.raises(QueryError):
        db.query(sql)


def test_database_holds_nothing_but_the_three_tables(db, tmp_path):
    plan = duckdb.connect()
    plan.execute("create table secret (x int)")
    plan = plan.execute("select json_serialize_sql('select * from secret')").fetchone()[0]
    for sql in (f"select * from read_duckdb/*x*/('{tmp_path}/t.duckdb', table_name='secret')", f"select * from json_execute_serialized_sql('{plan}')"):
        with pytest.raises(QueryError):
            db.query(sql)
    for sql in ("select table_name from information_schema.tables", "select table_name from duckdb_tables/*x*/()"):
        assert "secret" not in db.query(sql)


def test_no_query_can_change_what_a_later_one_sees(db, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".tmp").mkdir()
    for sql in ("with x as (insert into postings values (99, 'fake')) select 1", "with x as (copy (select 1 a) to '.tmp/z.csv') select 1"):
        with pytest.raises(QueryError):
            db.query(sql)
    assert db.query("select count(*) as n from postings") == "n\n40" and not list((tmp_path / ".tmp").iterdir())


def test_database_reads_and_truncates(db):
    assert db.query("with p as (select * from postings) select count(*) as n from p") == "n\n40"
    assert db.query("select posting_id from postings").endswith("(more rows not shown, limit 30)")


def test_parse_takes_last_object():
    assert parse('Sure: {"a": 1} then ```json\n{"b": {"c": 2}}\n```') == {"b": {"c": 2}}
    with pytest.raises(ValueError):
        parse("no json")


def test_loop_answers(db):
    s = answer(build(fake(QUERY, ANSWER), db, "loop"), "How many?")
    assert s["final"]["value"] == 40 and s["queries"][0]["result"].endswith("40")


def test_loop_with_native_tool_calls(db):
    class Tools(GenericFakeChatModel):
        def bind_tools(self, tools, **kw):
            return self

    call = AIMessage("", tool_calls=[{"name": "run_query", "args": {"sql": QUERY["sql"]}, "id": "c1"}])
    s = answer(build(Tools(messages=iter([call, AIMessage(json.dumps(ANSWER)), AIMessage(json.dumps(compare()))])), db, "audit", tools=True), "?")
    assert s["final"]["value"] == 40 and s["queries"][0]["result"].endswith("40") and s["messages"][2].tool_call_id == "c1"


def test_bad_reply_is_retried_then_fails(db):
    assert answer(build(fake("hm", ANSWER), db, "loop"), "?")["final"]["value"] == 40
    assert answer(build(fake("hm", "hm", "hm"), db, "loop"), "?")["final"]["action"] == "failed"


def test_loop_stops_after_too_many_queries(db):
    assert answer(build(fake(*[QUERY] * 20), db, "loop"), "?")["final"]["action"] == "failed"


def test_recheck_keeps_earlier_answer_if_review_breaks(db):
    assert answer(build(fake(ANSWER, *["hm"] * 6), db, "recheck"), "?")["final"]["value"] == 40


def test_audit_withholds_on_failed_assumption(db):
    s = answer(build(fake(QUERY, ANSWER, compare({"claim": "closed postings are included", "quote": QUOTE, "sql": ""}),
                          {"verdict": "fails", "reason": "They are not."}, {"ruling": "different", "reason": "Past postings are missing."}), db, "audit"), "?")
    assert s["final"] == {"action": "cannot_answer", "explanation": "Past postings are missing.", "withheld": 40}


def test_audit_keeps_answer_when_only_a_caveat_failed(db):
    s = answer(build(fake(QUERY, ANSWER, compare({"claim": "x", "quote": QUOTE, "sql": ""}), {"verdict": "fails", "reason": "r"}, {"ruling": "caveat", "reason": "Small."}), db, "audit"), "?")
    assert s["final"]["value"] == 40 and s["final"]["caveat"] == "Small."


def test_audit_ignores_invented_quote_and_broken_sql(db):
    s = answer(build(fake(QUERY, ANSWER, compare({"claim": "x", "quote": "The tables are wrong about everything here.", "sql": "select nope"})), db, "audit"), "?")
    assert s["final"]["action"] == "answer" and s["checks"][0]["verdict"] == "unclear"


def test_audit_passes_with_no_assumptions(db):
    assert answer(build(fake(QUERY, ANSWER, compare()), db, "audit"), "?")["final"]["value"] == 40


def test_matching():
    assert matches("$190,000", 190000.0, "usd") and matches(26.4, 26.1, "percent") and matches("Open AI", "openai", "name")
    assert not matches(27, 26.1, "percent") and not matches(103, 100.0, "count") and not matches("many", 3.0, "count")


def test_always_answering_and_always_refusing_both_score_zero():
    from bench.score import QUESTIONS
    for final in ({"action": "cannot_answer"}, None):
        runs = [{"id": i, "arm": "loop", "repeat": 0, "final": final or {"action": "answer", "value": q["gold"] or 1}, "usage": []} for i, q in QUESTIONS.items()]
        assert summary(runs)["arms"]["loop"]["paired"] == 0


def test_history_tracks_closures_and_survives_a_failed_board(tmp_path):
    from undercount.history import update

    def day(name, rows):
        path = tmp_path / f"{name}.duckdb"
        with duckdb.connect(str(path)) as con:
            con.execute("create table postings (posting_id text, company text, posted_date date)")
            con.executemany("insert into postings values (?, ?, date '2026-01-01')", rows)
        return path

    h = tmp_path / "it's.parquet"
    assert update(day("d1", [("1", "a"), ("2", "a"), ("3", "b")]), h, "2026-12-30") == (3, 0)
    assert update(day("d2", [("1", "a"), ("4", "a")]), h, "2026-12-31") == (4, 1)  # 2 closed, board b did not load
    assert duckdb.execute(f"select first_seen::text, last_seen::text from '{str(h).replace(chr(39), chr(39) * 2)}' where posting_id = '1'").fetchone() == ("2026-12-30", "2026-12-31")
