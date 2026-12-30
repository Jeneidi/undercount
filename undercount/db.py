"""Read-only SQL access. Every query an agent writes goes through here."""
from __future__ import annotations

import threading
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DICTIONARY = (Path(__file__).parent / "dictionary.md").read_text()
SHORT = (Path(__file__).parent / "dictionary_short.md").read_text()
TABLES = {"postings", "posting_skills", "companies"}


class QueryError(Exception):
    pass


class Database:
    """One locked-down connection. The three tables are copied into memory and the file is let go, so there is nothing else
    for the model's SQL to reach: no other table, no file, no network. Filtering names instead was tried and could be bypassed."""

    def __init__(self, path: Path = ROOT / "data/undercount.duckdb", timeout: float = 20, max_rows: int = 30):
        if not Path(path).exists():
            raise FileNotFoundError(f"{path} is missing. Run: python -m undercount.frozen load")
        self.con = duckdb.connect(":memory:", config={"threads": "2", "memory_limit": "2GB", "temp_directory": ""})
        quoted = str(path).replace("'", "''")
        self.con.execute(f"attach '{quoted}' as source (read_only)")
        for table in sorted(TABLES):
            self.con.execute(f"create table {table} as from source.main.{table}")
        self.con.execute("detach source")
        self.con.execute("set enable_external_access = false")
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
            cur.execute("begin transaction read only")  # an insert can hide inside a WITH clause
            cur.execute(sql)
            rows = cur.fetchmany(self.max_rows + 1)
            names = [d[0] for d in cur.description]
        except duckdb.InterruptException:
            raise QueryError(f"Stopped after {self.timeout:.0f} seconds.") from None
        except duckdb.Error as e:
            raise QueryError(str(e)[:600]) from None
        finally:
            timer.cancel()
            cur.close()
        lines = [" | ".join(names)] + [" | ".join("null" if v is None else str(v)[:80] for v in r) for r in rows[:self.max_rows]]
        if len(rows) > self.max_rows:
            lines.append(f"(more rows not shown, limit {self.max_rows})")
        return "\n".join(lines)[:8000]
