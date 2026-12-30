"""Scoring. The main number is paired accuracy: both questions of a pair must be right."""
from __future__ import annotations

import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = {q["id"]: q for q in json.loads((ROOT / "bench/questions.json").read_text())}


def matches(value, gold, unit: str) -> bool:
    """Names ignore case and punctuation. Percentages may be off by 0.5 points, other numbers by 1%."""
    if isinstance(gold, str):
        clean = lambda s: re.sub(r"[^a-z0-9+#]", "", str(s).lower())
        return clean(value).startswith(clean(gold))  # "December 2026" for "December"
    try:
        number = float(re.sub(r"[,$%\s]", "", str(value)))
    except ValueError:
        return False
    return abs(number - gold) <= (0.5 if unit == "percent" else 0.01 * abs(gold))


def correct(run: dict) -> bool:
    q, final = QUESTIONS[run["id"]], run["final"]
    if not q["answerable"]:
        return final["action"] == "cannot_answer"
    return final["action"] == "answer" and matches(final.get("value"), q["gold"], q["unit"])


def table(runs: list[dict]) -> dict:
    """arm -> pair -> repeat -> (answerable right, unanswerable right)"""
    out: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    for r in runs:
        q = QUESTIONS[r["id"]]
        out[r["arm"]][q["pair"]][r["repeat"]][q["answerable"]] = correct(r)
    return out


def pair_means(pairs: dict) -> dict[str, tuple[float, float, float]]:
    """pair -> (both right, answerable right, unanswerable right), averaged over repeats"""
    out = {}
    for name, reps in pairs.items():
        full = [v for v in reps.values() if len(v) == 2]
        if full:
            out[name] = tuple(sum(x) / len(full) for x in zip(*[(v[True] and v[False], v[True], v[False]) for v in full]))
    return out


def interval(values: list[float], n: int = 10_000) -> tuple[float, float]:
    rng = random.Random(0)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(n))
    return means[int(n * 0.025)], means[int(n * 0.975)]


def family_interval(diffs: dict[str, float], n: int = 10_000) -> tuple[float, float]:
    """The harsher question: would it hold for other kinds of trap? Families are drawn, not pairs. Seven is few, so this is rough."""
    groups: dict = defaultdict(list)
    for pair, d in diffs.items():
        groups[pair.rsplit("-", 2)[0]].append(d)
    rng, names, means = random.Random(0), sorted(groups), []
    for _ in range(n):
        drawn = [d for f in rng.choices(names, k=len(names)) for d in groups[f]]
        means.append(sum(drawn) / len(drawn))
    means.sort()
    return means[int(n * 0.025)], means[int(n * 0.975)]


def summary(runs: list[dict]) -> dict:
    t = table(runs)
    seen = {q["pair"]: q["seen_family"] for q in QUESTIONS.values()}
    out: dict = {"arms": {}, "differences": {}}
    means = {arm: pair_means(p) for arm, p in t.items()}
    for arm, m in means.items():
        mine = [r for r in runs if r["arm"] == arm]
        col = lambda i, keep=lambda p: True: [v[i] for p, v in m.items() if keep(p)]
        avg = lambda xs: round(100 * sum(xs) / len(xs), 1) if xs else None
        families = sorted({QUESTIONS[r["id"]]["family"] for r in mine})
        out["arms"][arm] = {
            "pairs": len(m), "runs": len(mine), "paired": avg(col(0)), "paired_ci": [round(100 * x, 1) for x in interval(col(0))],
            "answerable_right": avg(col(1)), "unanswerable_caught": avg(col(2)),
            "paired_seen": avg(col(0, lambda p: seen[p])), "paired_new": avg(col(0, lambda p: not seen[p])),
            "by_family": {f: avg(col(0, lambda p: p.startswith(f + "-"))) for f in families},
            "failed": sum(r["final"]["action"] == "failed" for r in mine),
            "tokens_in": round(sum(u["in"] for r in mine for u in r["usage"]) / len(mine)),
            "tokens_out": round(sum(u["out"] for r in mine for u in r["usage"]) / len(mine)),
            "calls": round(sum(len(r["usage"]) for r in mine) / len(mine), 1)}
    for other in means:
        if other != "audit" and "audit" in means:
            for label, keep in (("all", lambda p: True), ("new", lambda p: not seen[p])):
                by_pair = {p: means["audit"][p][0] - means[other][p][0] for p in means["audit"] if p in means[other] and keep(p)}
                d = list(by_pair.values())
                if d:
                    out["differences"][f"audit - {other} ({label})"] = [round(100 * x, 1) for x in (sum(d) / len(d), *interval(d), *family_interval(by_pair))]
    return out


if __name__ == "__main__":
    for path in sys.argv[1:]:
        s = summary([json.loads(x) for x in Path(path).read_text().splitlines()])
        print(path)
        for arm, a in s["arms"].items():
            print(f"  {arm:8} both {a['paired']} {a['paired_ci']}  ok {a['answerable_right']}  caught {a['unanswerable_caught']}  "
                  f"seen {a['paired_seen']}  new {a['paired_new']}  calls {a['calls']}  tokens {a['tokens_in']}/{a['tokens_out']}  failed {a['failed']}")
        for family in next(iter(s["arms"].values()))["by_family"]:
            print(f"  {family:25}", "  ".join(f"{arm} {a['by_family'][family]}" for arm, a in s["arms"].items()))
        for k, v in s["differences"].items():
            print(f"  {k}: {v[0]} [{v[1]}, {v[2]}]  over families [{v[3]}, {v[4]}]")
