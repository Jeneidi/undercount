"""Compute the correct value for every answerable question and write bench/questions.json."""
import json
from pathlib import Path

import duckdb

from bench.pairs import DEV, PAIRS

ROOT = Path(__file__).resolve().parent.parent


def build(db: Path = ROOT / "data/undercount.duckdb") -> list[dict]:
    con, out = duckdb.connect(str(db), read_only=True), []
    for p in PAIRS:
        rows = con.execute(p["sql"]).fetchall()
        assert len(rows) == 1 and rows[0][0] is not None, p["pair"]
        gold = rows[0][0] if isinstance(rows[0][0], str) else float(rows[0][0])
        base = {k: p[k] for k in ("pair", "family", "split", "unit")} | {"seen_family": p["family"] in DEV}
        out.append(base | {"id": p["pair"] + "-ok", "question": p["ok"], "answerable": True, "gold": gold, "sql": p["sql"]})
        out.append(base | {"id": p["pair"] + "-bad", "question": p["bad"], "answerable": False, "gold": None, "why": p["why"]})
    return out


if __name__ == "__main__":
    q = build()
    (ROOT / "bench/questions.json").write_text(json.dumps(q, indent=1) + "\n")
    print(len(q), "questions,", sum(x["split"] == "test" for x in q) // 2, "test pairs,", sum(x["split"] == "dev" for x in q) // 2, "dev pairs")
    for x in q:
        if x["answerable"]:
            print(f"{x['id']:34} {x['gold']}")
