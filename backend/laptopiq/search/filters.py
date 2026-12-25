"""Hard filters: exact conditions on known specs, run as SQL. Never decided by similarity."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

NUMERIC = {
    "price_usd", "ram_gb", "storage_gb", "screen_inches", "weight_kg", "battery_wh",
    "refresh_hz", "gpu_vram_gb", "resolution_height", "brightness_nits", "intel_generation",
}
CATEGORICAL = {"brand", "os", "gpu_type", "panel_type", "cpu_maker", "cpu_family"}
OPERATORS = {
    **dict.fromkeys(NUMERIC, {"<=", ">=", "="}),
    **dict.fromkeys(CATEGORICAL, {"in", "not in"}),
    "touchscreen": {"="},
    "model": {"contains", "not contains"},
    "gpu": {"contains", "not contains"},
    "cpu_name": {"contains"},
}


@dataclass(frozen=True)
class Filter:
    """One condition. `label` is what the user sees, `source` is the text it came from."""

    field: str
    op: str
    value: Any
    label: str = ""
    source: str = ""

    def __post_init__(self) -> None:
        # Column and operator names go into the SQL text, so only listed ones are allowed.
        if self.op not in OPERATORS.get(self.field, ()):
            raise ValueError(f"unsupported filter: {self.field} {self.op}")
        if self.op in ("in", "not in", "contains", "not contains"):
            if not (isinstance(self.value, tuple) and self.value
                    and all(isinstance(v, str) for v in self.value)):
                raise ValueError(f"{self.field} {self.op} needs a non-empty tuple of text")
        elif not isinstance(self.value, (int, float)):
            raise ValueError(f"{self.field} {self.op} needs a number")

    def sql(self) -> tuple[str, list[Any]]:
        """A condition that is true only for a known, matching value."""
        if self.op in ("<=", ">=", "="):
            return f"{self.field} {self.op} ?", [self.value]
        if self.op in ("in", "not in"):
            marks = ", ".join("?" * len(self.value))
            return f"{self.field} {self.op.upper()} ({marks})", list(self.value)
        parts, params = [], []
        for text in self.value:
            if self.field == "gpu":
                # Whole words, and 'RTX 4060' must not also return the faster 'RTX 4060 Ti'.
                part = "(' ' || gpu || ' ') LIKE ?"
                params.append(f"% {text} %")
                if not text.casefold().endswith((" ti", " super")):
                    part += " AND gpu NOT LIKE ?"
                    params.append(f"%{text} Ti%")
            else:
                part = f"{self.field} LIKE ?"
                params.append(f"%{text}%")
            parts.append(f"({part})")
        joined = f"({' OR '.join(parts)})"
        return (f"NOT {joined}" if self.op == "not contains" else joined), params


@dataclass(frozen=True)
class Matches:
    ids: tuple[int, ...]
    unknown: int  # laptops that pass every filter with a known spec, but lack at least one spec


def _where(filters: Sequence[Filter], allow_unknown: bool = False) -> tuple[str, list[Any]]:
    clauses, params = [], []
    for item in filters:
        clause, values = item.sql()
        clauses.append(f"({clause} OR {item.field} IS NULL)" if allow_unknown else f"({clause})")
        params += values
    return " AND ".join(clauses) or "1", params


def matching(con: sqlite3.Connection, filters: Sequence[Filter]) -> Matches:
    """One pass over the table: laptops that may fit, each marked as certain or not."""
    sure, sure_params = _where(filters)
    maybe, maybe_params = _where(filters, allow_unknown=True)
    rows = con.execute(f"SELECT id, {sure} FROM laptops WHERE {maybe} ORDER BY id",
                       [*sure_params, *maybe_params]).fetchall()
    ids = tuple(laptop for laptop, certain in rows if certain)
    return Matches(ids, len(rows) - len(ids))


@dataclass(frozen=True)
class Relaxation:
    dropped: Filter
    count: int  # laptops that match once this one filter is dropped


def relaxations(con: sqlite3.Connection, filters: Sequence[Filter]) -> list[Relaxation]:
    """When nothing matches: which single filter stands in the way?"""
    found = []
    for item in filters:
        rest = [f for f in filters if f is not item]
        count = len(matching(con, rest).ids) if rest else 0
        if count:
            found.append(Relaxation(item, count))
    return found


def nearest(
    con: sqlite3.Connection, filters: Sequence[Filter], limit: int = 5
) -> list[tuple[int, Filter]]:
    """Laptops that miss exactly one numeric filter, smallest miss first, with the missed filter."""
    options: list[tuple[float, int, Filter]] = []
    for item in filters:
        if item.field not in NUMERIC or not item.value:
            continue
        where, params = _where([f for f in filters if f is not item])
        rows = con.execute(
            f"SELECT id, abs({item.field} - ?) / ? AS miss FROM laptops "
            f"WHERE {where} AND {item.field} IS NOT NULL ORDER BY miss, id LIMIT ?",
            [item.value, item.value, *params, limit],
        )
        options += [(miss, laptop, item) for laptop, miss in rows]
    options.sort(key=lambda option: option[:2])
    return [(laptop, item) for _, laptop, item in options[:limit]]
