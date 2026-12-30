"""Fold today's snapshot into a running record of when each posting was first and last seen open.

One snapshot cannot say how many jobs were posted last June, because the ones that closed are gone.
A record kept every day can, from the day it starts.
"""
import sys
from pathlib import Path

import duckdb

from undercount.db import ROOT


def update(db: Path, history: Path, day: str) -> tuple[int, int]:
    """Returns (postings on record, postings now closed)."""
    con = duckdb.connect()
    quoted = lambda path: str(path).replace("'", "''")
    con.execute(f"attach '{quoted(db)}' as today (read_only)")
    old = f"from '{quoted(history)}'" if history.exists() else "select null::varchar posting_id, null::varchar company, null::date posted_date, null::date first_seen, null::date last_seen where false"
    con.execute(f"create table old as {old}")
    con.execute("""create table new as
        select posting_id, coalesce(t.company, o.company) as company, coalesce(t.posted_date, o.posted_date) as posted_date,
               coalesce(o.first_seen, $day::date) as first_seen,
               case when t.posting_id is null then o.last_seen else greatest(coalesce(o.last_seen, $day::date), $day::date) end as last_seen
        from old o full join today.main.postings t using (posting_id)""", {"day": day})
    con.execute(f"copy (from new order by posting_id) to '{quoted(history)}.tmp' (format parquet, compression zstd)")
    Path(f"{history}.tmp").replace(history)
    # Compared with the company's own latest day, so a board that failed to load today does not look like a closed company.
    return con.execute("""select count(*), count(*) filter (last_seen < company_last)
        from (select last_seen, max(last_seen) over (partition by company) as company_last from new)""").fetchone()


if __name__ == "__main__":
    total, closed = update(ROOT / "data/undercount.duckdb", Path(sys.argv[1]), sys.argv[2])
    print(f"{total} postings on record, {closed} of them closed")
