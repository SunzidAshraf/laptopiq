"""Write the validated catalogue to SQLite, with a full-text index for keyword search."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pandas as pd

SCHEMA_VERSION = 2

_SQL_TYPES = {"i": "INTEGER", "u": "INTEGER", "b": "INTEGER", "f": "REAL"}
_NOT_NULL = {"source", "brand", "model", "cpu", "cpu_name", "family", "description",
             "has_own_review"}
_CHECKS = {
    "source": "source IN ('notebookcheck', 'kaggle')",
    "price_usd": "price_usd > 0",
    "ram_gb": "ram_gb > 0",
    "storage_gb": "storage_gb > 0",
    "weight_kg": "weight_kg > 0",
    "gpu_type": "gpu_type IN ('dedicated', 'integrated')",
}
_INDEXED = ("price_usd", "brand", "ram_gb", "storage_gb", "gpu_type", "screen_inches",
            "weight_kg", "os", "cpu_maker", "family")
_FTS_COLUMNS = ("model", "cpu_name", "gpu", "description")
# Cons are left out: a search for "quiet fan" must not find "fan is not quiet".
_REVIEW_FTS_COLUMNS = ("summary", "pros")


def _column_sql(name: str, dtype: object) -> str:
    if name == "id":
        return "id INTEGER PRIMARY KEY"
    sql = f"{name} {_SQL_TYPES.get(getattr(dtype, 'kind', 'O'), 'TEXT')}"
    if name in _NOT_NULL:
        sql += " NOT NULL"
    if name in _CHECKS:
        sql += f" CHECK ({_CHECKS[name]})"
    return sql


def _rows(df: pd.DataFrame) -> list[tuple]:
    """Plain Python values, with every missing marker turned into None."""
    clean = df.astype(object).where(df.notna(), None)
    return [
        tuple(int(v) if isinstance(v, bool) else v for v in row)
        for row in clean.itertuples(index=False, name=None)
    ]


def write_database(
    path: Path, laptops: pd.DataFrame, reviews: pd.DataFrame, meta: dict[str, str]
) -> None:
    """Build beside the target, then swap, so a failed build never leaves a broken database."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    con = sqlite3.connect(temporary)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        columns = ",\n  ".join(_column_sql(c, laptops[c].dtype) for c in laptops.columns)
        con.execute(f"CREATE TABLE laptops (\n  {columns}\n)")
        con.execute(
            "CREATE TABLE reviews (id INTEGER PRIMARY KEY REFERENCES laptops(id), "
            "summary TEXT, pros TEXT, cons TEXT, review TEXT NOT NULL)"
        )
        con.execute("CREATE TABLE dataset_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

        for table, df in (("laptops", laptops), ("reviews", reviews)):
            marks = ", ".join("?" * len(df.columns))
            con.executemany(
                f"INSERT INTO {table} ({', '.join(df.columns)}) VALUES ({marks})", _rows(df)
            )
        con.executemany(
            "INSERT INTO dataset_meta VALUES (?, ?)",
            {**meta, "schema_version": str(SCHEMA_VERSION)}.items(),
        )
        for c in _INDEXED:
            con.execute(f"CREATE INDEX idx_laptops_{c} ON laptops ({c})")
        con.execute(
            f"CREATE VIRTUAL TABLE laptops_fts USING fts5({', '.join(_FTS_COLUMNS)}, "
            "content='laptops', content_rowid='id', tokenize='porter unicode61')"
        )
        con.execute("INSERT INTO laptops_fts (laptops_fts) VALUES ('rebuild')")
        con.execute(
            f"CREATE VIRTUAL TABLE reviews_fts USING fts5({', '.join(_REVIEW_FTS_COLUMNS)}, "
            "content='reviews', content_rowid='id', tokenize='porter unicode61')"
        )
        con.execute("INSERT INTO reviews_fts (reviews_fts) VALUES ('rebuild')")
        con.commit()
        problems = con.execute("PRAGMA foreign_key_check").fetchall()
        intact = con.execute("PRAGMA integrity_check").fetchone()[0]
        if problems or intact != "ok":
            raise sqlite3.IntegrityError(f"database check failed: {intact}, {problems[:5]}")
        con.execute("ANALYZE")
        con.commit()
    except BaseException:
        con.close()
        temporary.unlink(missing_ok=True)
        raise
    con.close()
    os.replace(temporary, path)
