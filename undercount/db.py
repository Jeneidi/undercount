"""Read-only SQL access. Every query an agent writes goes through here."""
from __future__ import annotations

import re
import threading
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DICTIONARY = (Path(__file__).parent / "dictionary.md").read_text()
SHORT = (Path(__file__).parent / "dictionary_short.md").read_text()
TABLES = {"postings", "posting_skills", "companies"}
# Functions that read files, other databases or the catalog. DuckDB does not list them as tables, so the table check misses them.
BLOCKED = re.compile(r"\b(read_\w+|\w*_scan|scan_\w+|pragma_\w+|duckdb_\w+|parquet_\w+|sniff_\w+|glob|query|query_table)\W*\(|\bsqlite_\w+", re.I)


class QueryError(Exception):
    pass


class Database:
    """One locked-down connection. The model's SQL cannot write, read files or reach the network."""

    def __init__(self, path: Path = ROOT / "data/undercount.duckdb", timeout: float = 20, max_rows: int = 30):
        self.con = duckdb.connect(str(path), read_only=True,
                                  config={"enable_external_access": "false", "threads": "2", "memory_limit": "2GB"})
        self.con.execute("set lock_configuration = true")
        self.timeout, self.max_rows = timeout, max_rows

    def query(self, sql: str) -> str:
        """Run one SELECT and return a small text table."""
        try:
            statements = duckdb.extract_statements(sql)
        except duckdb.Error as e:
            raise QueryError(str(e)[:600]) from None
        if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
            raise QueryError("Send exactly one SELECT statement.")
        if found := BLOCKED.search(sql):
            raise QueryError(f"Not allowed: {found.group(0).strip('( ')}. Query the three tables only.")
        cur = self.con.cursor()
        try:
            used = {t.lower().split(".")[-1] for t in cur.get_table_names(sql)}
        except duckdb.Error as e:
            raise QueryError(str(e)[:600]) from None
        if used - TABLES:
            raise QueryError(f"Unknown table: {', '.join(sorted(used - TABLES))}. Use {', '.join(sorted(TABLES))}.")
        timer = threading.Timer(self.timeout, cur.interrupt)
        timer.start()
        try:
            cur.execute(sql)
            rows = cur.fetchmany(self.max_rows + 1)
            names = [d[0] for d in cur.description]
        except duckdb.InterruptException:
            raise QueryError(f"Stopped after {self.timeout:.0f} seconds.") from None
        except duckdb.Error as e:
            raise QueryError(str(e)[:600]) from None
        finally:
            timer.cancel()
        lines = [" | ".join(names)] + [" | ".join("null" if v is None else str(v)[:80] for v in r) for r in rows[:self.max_rows]]
        if len(rows) > self.max_rows:
            lines.append(f"(more rows not shown, limit {self.max_rows})")
        return "\n".join(lines)
