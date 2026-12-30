"""Run agents over the questions and append one JSON line per run. Safe to stop and start again."""
from __future__ import annotations

import argparse
import json
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from langchain_openai import ChatOpenAI

from bench.claude_cli import ClaudeCLI
from undercount.agent import ARMS, answer, build
from undercount.db import DICTIONARY, SHORT, Database

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--model", required=True)
    a.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    a.add_argument("--effort", default=None)
    a.add_argument("--arms", nargs="+", default=["loop", "warned", "recheck", "audit"], choices=ARMS)
    a.add_argument("--split", default="dev", choices=["dev", "test"])
    a.add_argument("--notes", default="full", choices=["full", "short"], help="which data dictionary the agents get")
    a.add_argument("--tools", action="store_true", help="run queries through the model's own tool format, not JSON text")
    a.add_argument("--repeats", type=int, default=1)
    a.add_argument("--workers", type=int, default=16)
    a.add_argument("--out", required=True)
    o = a.parse_args()
    out = Path(o.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {(r["id"], r["arm"], r["repeat"]) for r in map(json.loads, out.read_text().splitlines())} if out.exists() else set()
    questions = [q for q in json.loads((ROOT / "bench/questions.json").read_text()) if q["split"] == o.split]
    jobs = [(q, arm, r) for r in range(o.repeats) for q in questions for arm in o.arms if (q["id"], arm, r) not in done]
    db, lock = Database(), threading.Lock()
    if db.query("select count(*) from postings") != "count_star()\n14752":
        raise SystemExit("The saved answers belong to the snapshot of 30 December 2026. Move data/undercount.duckdb away and run: python -m undercount.frozen load")

    def one(job) -> bool:
        q, arm, repeat = job
        extra = {"reasoning_effort": o.effort} if o.effort else {}
        model = ClaudeCLI(model=o.model) if o.model.startswith("claude-") else ChatOpenAI(model=o.model, base_url=o.base_url, api_key="local", temperature=0.7, seed=repeat, max_tokens=8000, timeout=600, max_retries=3, **extra)
        start = time.time()
        try:
            s = answer(build(model, db, arm, notes=SHORT if o.notes == "short" else DICTIONARY, tools=o.tools), q["question"])
        except Exception:  # an outside failure (server gone): not written, so the next start runs it again
            traceback.print_exc()
            return False
        row = {"id": q["id"], "arm": arm, "repeat": repeat, "final": s["final"], "queries": s.get("queries", []), "checks": s.get("checks", []),
               "usage": s["usage"], "secs": round(time.time() - start, 1)}
        with lock, out.open("a") as f:
            f.write(json.dumps(row) + "\n")
        return True

    with ThreadPoolExecutor(o.workers) as pool:
        ok = list(pool.map(one, jobs))
    print(f"{sum(ok)} of {len(jobs)} runs finished, {len(done)} were already there")
    raise SystemExit(0 if all(ok) else 1)


if __name__ == "__main__":
    main()
