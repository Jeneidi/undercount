"""Pull every open posting from public job-board APIs into one Parquet snapshot.

Greenhouse, Ashby and Lever publish these endpoints for embedding careers pages. No login, no
scraping. Full descriptions stay on this machine (data/raw is git-ignored): the text belongs to
the employers, so only derived columns and links are ever published.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "undercount/0.1 (job-board research snapshot)", "Accept": "application/json"}
COLUMNS = ["source", "board", "posting_id", "title", "location", "department", "employment_type", "workplace",
           "posted_at", "updated_at", "url", "pay_min", "pay_max", "pay_currency", "pay_interval", "description"]


def get(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def text(raw: str | None) -> str:
    """Unescape before stripping tags: some boards send doubly escaped HTML."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(raw or "")))).strip()


def when(value) -> str | None:
    if value in (None, ""):
        return None
    t = dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc) if isinstance(value, (int, float)) \
        else dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return t.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def row(**kw) -> dict:
    return {c: kw.get(c) for c in COLUMNS}


def greenhouse(board: str) -> list[dict]:
    jobs = get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")["jobs"]
    return [row(source="greenhouse", board=board, posting_id=str(j["id"]), title=j["title"],
                location=(j.get("location") or {}).get("name"),
                department=((j.get("departments") or [{}])[0] or {}).get("name"),
                posted_at=when(j.get("first_published")), updated_at=when(j.get("updated_at")),
                url=j["absolute_url"], description=text(j.get("content"))) for j in jobs]


def ashby(board: str) -> list[dict]:
    out = []
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true")["jobs"]:
        pay = next((c for c in (j.get("compensation") or {}).get("summaryComponents") or []
                    if c.get("compensationType") == "Salary" and c.get("minValue")), {})
        out.append(row(source="ashby", board=board, posting_id=j["id"], title=j["title"], location=j.get("location"),
                       department=j.get("department"), employment_type=j.get("employmentType"),
                       workplace=j.get("workplaceType"), posted_at=when(j.get("publishedAt")), url=j.get("jobUrl"),
                       pay_min=pay.get("minValue"), pay_max=pay.get("maxValue"), pay_currency=pay.get("currencyCode"),
                       pay_interval=pay.get("interval"), description=text(j.get("descriptionHtml"))))
    return out


def lever(board: str) -> list[dict]:
    out = []
    for j in get(f"https://api.lever.co/v0/postings/{board}?mode=json"):
        c, pay = j.get("categories") or {}, j.get("salaryRange") or {}
        body = " ".join([j.get("description") or "", *(f"{x['text']} {x['content']}" for x in j.get("lists") or []),
                         j.get("additional") or ""])
        out.append(row(source="lever", board=board, posting_id=j["id"], title=j["text"], location=c.get("location"),
                       department=c.get("team"), employment_type=c.get("commitment"), workplace=j.get("workplaceType"),
                       posted_at=when(j.get("createdAt")), url=j.get("hostedUrl"), pay_min=pay.get("min"),
                       pay_max=pay.get("max"), pay_currency=pay.get("currency"), pay_interval=pay.get("interval"),
                       description=text(body)))
    return out


FETCH = {"greenhouse": greenhouse, "ashby": ashby, "lever": lever}


def one(item: tuple[str, str]):
    source, board = item
    error = ""
    for _ in range(3):
        try:
            return item, FETCH[source](board), None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return item, [], "404 (board moved or closed)"
            error = f"HTTP {e.code}"
        except Exception as e:  # network errors and malformed payloads are both reported, never swallowed
            error = f"{type(e).__name__}: {e}"
    return item, [], error


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--boards", type=Path, default=ROOT / "data/boards.json")
    ap.add_argument("--out", type=Path, default=ROOT / "data/raw")
    a = ap.parse_args()
    boards = json.loads(a.boards.read_text())
    items = [(s, b) for s in FETCH for b in boards[s]]
    taken = dt.datetime.now(dt.timezone.utc)
    rows, failed = [], {}
    with ThreadPoolExecutor(12) as pool:
        for (s, b), got, err in pool.map(one, items):
            rows += got
            if err:
                failed[f"{s}:{b}"] = err
    if len(failed) > len(items) * 0.2:
        print(f"refusing to write: {len(failed)} of {len(items)} boards failed: {failed}", file=sys.stderr)
        return 1
    for r in rows:
        r["snapshot_at"] = taken.isoformat(timespec="seconds")
    f64 = {"pay_min", "pay_max"}
    schema = pa.schema([(c, pa.float64() if c in f64 else pa.string()) for c in [*COLUMNS, "snapshot_at"]])
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"snapshot_{taken:%Y%m%dT%H%M%SZ}.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path, compression="zstd")
    path.with_suffix(".json").write_text(json.dumps({"taken": taken.isoformat(), "boards": len(items), "rows": len(rows), "failed": failed}, indent=1))
    print(f"{len(rows)} postings from {len(items) - len(failed)} of {len(items)} boards -> {path.name}")
    for k, v in failed.items():
        print("  failed", k, v)
    return 0


if __name__ == "__main__":
    sys.exit(main())
