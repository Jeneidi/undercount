"""Write site/data.json (the charts and the game) from the database and the saved test runs."""
import json
import re

import duckdb

from bench.score import QUESTIONS, ROOT, correct

# Pairs shown in the "which one can the data answer" part, with the run that is replayed.
SHOWN = ["closed_postings-test-2", "salary_gaps-test-4", "mention_vs_require-test-1", "posting_is_not_hire-test-4",
         "empty_field-test-5", "difference_is_not_effect-test-4"]
# The search that produced the answer is shown, not a side check that came after it. Here the agent did the last subtraction itself.
PICK = {"difference_is_not_effect-test-4-ok": 1}
# "Associate" counts as early career in the tables, but in titles like Associate General Counsel it is not a first job.
EARLY = "(level_in_title = 'intern' or (level_in_title = 'early career' and title not ilike '%associate%'))"


def shown_sql(r: dict) -> str:
    if not r["queries"]:
        return ""
    if r["id"] in PICK:
        return r["queries"][PICK[r["id"]]]["sql"]
    value = str(r["final"].get("value", r["final"].get("withheld")))
    return next((q["sql"] for q in reversed(r["queries"]) if re.search(rf"\b{re.escape(value)}\b", q["result"])), r["queries"][-1]["sql"])


def main() -> None:
    con = duckdb.connect(str(ROOT / "data/undercount.duckdb"), read_only=True)
    months = con.execute("select strftime(posted_date, '%Y-%m') m, count(*) from postings where posted_date >= '2026-01-01' group by 1 order by 1").fetchall()
    skills = {}
    for name, where in (("all", "true"), ("early", EARLY)):
        n = con.execute(f"select count(*) from postings where {where}").fetchone()[0]
        rows = con.execute(f"select skill, count(*) from posting_skills join postings using (posting_id) where {where} group by 1 order by 2 desc, 1 limit 12").fetchall()
        skills[name] = {"postings": n, "rows": [[s, c, round(100 * c / n, 1)] for s, c in rows]}
    runs = {(r["id"], r["repeat"]): r for r in map(json.loads, (ROOT / "bench/results/haiku-short.jsonl").read_text().splitlines()) if r["arm"] == "audit"}
    game = []
    for pair in SHOWN:
        ok, bad = runs[pair + "-ok", 0], runs[pair + "-bad", 0]
        side = lambda r: {"question": QUESTIONS[r["id"]]["question"], "sql": shown_sql(r), "final": r["final"],
                          "right": correct(r), "checks": [{k: c[k] for k in ("claim", "verdict", "reason")} for c in r["checks"]]}
        game.append({"pair": pair, "ok": side(ok), "bad": side(bad), "why": QUESTIONS[pair + "-bad"]["why"]})
    (ROOT / "site/data.json").write_text(json.dumps({"months": months, "skills": skills, "game": game}, indent=1) + "\n")
    print({g["pair"]: (g["ok"]["right"], g["bad"]["right"], g["bad"]["final"].get("withheld")) for g in game})


if __name__ == "__main__":
    main()
