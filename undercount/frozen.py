"""The benchmark tables, saved in the repository so anyone can repeat the test on the same data.

`save` writes them from the built database. `load` builds data/undercount.duckdb from them.
"""
import sys

import duckdb

from undercount.db import ROOT, TABLES

DB, FROZEN = ROOT / "data/undercount.duckdb", ROOT / "data/frozen"


def save() -> None:
    with duckdb.connect(str(DB), read_only=True) as con:
        for t in sorted(TABLES):
            con.execute(f"copy (from main.{t} order by all) to '{FROZEN / t}.parquet' (format parquet, compression zstd)")


def load() -> None:
    if DB.exists():
        raise SystemExit(f"{DB} already exists. Move it away first.")
    with duckdb.connect(str(DB)) as con:
        for t in sorted(TABLES):
            con.execute(f"create table {t} as from '{FROZEN / t}.parquet'")


if __name__ == "__main__":
    {"save": save, "load": load}[sys.argv[1]]()
