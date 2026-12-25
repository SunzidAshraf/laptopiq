"""Browse all laptops, and everything known about one. Only the database: no AI."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from laptopiq.chat import Assistant, ChatState
from laptopiq.recommend import PROFILES, Recommender
from laptopiq.search.filters import Filter, matching
from laptopiq.search.query import BDT_PER_USD

Sort = Literal["score", "price", "price_desc", "weight", "ram", "screen", "battery", "name"]
# Laptops where the value is unknown always come last.
_ORDER: dict[str, tuple[str, str]] = {
    "price": ("price_usd", "ASC"), "price_desc": ("price_usd", "DESC"),
    "weight": ("weight_kg", "ASC"), "ram": ("ram_gb", "DESC"),
    "screen": ("screen_inches", "DESC"), "battery": ("battery_wh", "DESC"),
    "name": ("model COLLATE NOCASE", "ASC"),
}
SORTS = ("score", *_ORDER)
PAGE_SIZE = 24
RELATED = 6
_FACETS = ("brand", "cpu_maker", "os", "panel_type", "gpu_type")
_EXTRA = ("cpu", "cpu_cores", "gpu_vram_gb", "ssd_gb", "hdd_gb", "brightness_nits",
          "dimension_width_mm", "dimension_depth_mm", "dimension_height_mm",
          "connectivity", "camera", "extras", "ram_status", "storage_status")


@dataclass(frozen=True)
class Request:
    words: str = ""
    filters: tuple[Filter, ...] = ()
    reviewed: bool = False
    use: str = "general"
    sort: str = "score"
    page: int = 1
    taka: bool = False


@dataclass
class Page:
    laptops: list[dict[str, Any]] = field(default_factory=list)
    total: int = 0
    unknown: int = 0  # left out only because a filtered spec is not known
    page: int = 1
    pages: int = 1


class Catalog:
    def __init__(self, con: sqlite3.Connection, assistant: Assistant) -> None:
        self._con, self._assistant = con, assistant
        self._recommender: Recommender = assistant.recommender
        self._facets = self._count_facets()

    # ---- all laptops ---------------------------------------------------------------------------

    @property
    def facets(self) -> dict[str, Any]:
        return self._facets

    def _count_facets(self) -> dict[str, Any]:
        lists = {
            name: [{"value": value, "count": n} for value, n in self._con.execute(
                f"SELECT {name}, count(*) FROM laptops WHERE {name} NOT NULL "
                f"GROUP BY 1 ORDER BY 2 DESC, 1")]
            for name in _FACETS}
        total, reviewed = self._con.execute(
            "SELECT count(*), sum(has_own_review) FROM laptops").fetchone()
        return {**lists, "total": total, "reviewed": reviewed, "bdt_per_usd": BDT_PER_USD,
                "uses": {name: profile.label for name, profile in PROFILES.items()}}

    def _named(self, words: str) -> set[int] | None:
        """Laptops whose model, processor or graphics name has every word."""
        parts = re.findall(r"[^\s,;]+", words.lower())[:8]
        if not parts:
            return None
        text = "lower(model || ' ' || cpu_name || ' ' || coalesce(gpu, ''))"
        where = " AND ".join(f"instr({text}, ?) > 0" for _ in parts)  # not LIKE: % and _ are text
        return {row[0] for row in self._con.execute(f"SELECT id FROM laptops WHERE {where}", parts)}

    def browse(self, request: Request) -> Page:
        found = matching(self._con, request.filters)
        ids, unknown = set(found.ids), found.unknown
        named = self._named(request.words)
        limits = [] if named is None else [named]
        if request.reviewed:
            limits.append({row[0] for row in self._con.execute(
                "SELECT id FROM laptops WHERE has_own_review = 1")})
        if limits:
            allowed = set.intersection(*limits)
            if unknown:
                unknown = len(set(self._maybe(request.filters)) & allowed) - len(ids & allowed)
            ids &= allowed
        order = self._order(ids, request)
        pages = max(1, -(-len(order) // PAGE_SIZE))
        page = min(request.page, pages)
        start = (page - 1) * PAGE_SIZE
        state = ChatState(use=request.use, taka=request.taka)
        return Page([self._assistant.card(i, state) for i in order[start:start + PAGE_SIZE]],
                    len(order), unknown, page, pages)

    def _maybe(self, filters: Sequence[Filter]) -> list[int]:
        """Laptops that pass every filter for which their spec is known."""
        clauses, params = [], []
        for item in filters:
            clause, values = item.sql()
            clauses.append(f"({clause} OR {item.field} IS NULL)")
            params += values
        return [r[0] for r in self._con.execute(
            f"SELECT id FROM laptops WHERE {' AND '.join(clauses) or '1'}", params)]

    def _order(self, ids: set[int], request: Request) -> list[int]:
        if request.sort == "score":
            return self._recommender.ranking(request.use, ids)
        column, way = _ORDER[request.sort]
        return [r[0] for r in self._con.execute(
            f"SELECT id FROM laptops ORDER BY {column.split()[0]} IS NULL, {column} {way}, id")
            if r[0] in ids]

    # ---- one laptop ----------------------------------------------------------------------------

    def details(self, laptop: int, use: str = "general", taka: bool = False) -> dict[str, Any]:
        """Raises KeyError for an unknown id."""
        state = ChatState(use=use, taka=taka)
        card = self._assistant.card(laptop, state)
        row = self._assistant.row(laptop)
        for name in _EXTRA:
            card[name] = row[name] or None
        card["scores"] = [{"use": name, "label": profile.label,
                           "score": self._recommender.fit(laptop, name).score}
                          for name, profile in PROFILES.items()]
        variants = [r[0] for r in self._con.execute(
            "SELECT id FROM laptops WHERE family = ? AND brand = ? AND id != ? "
            "ORDER BY price_usd IS NULL, price_usd, id", [row["family"], row["brand"], laptop])]
        return {"laptop": card, "variant_count": len(variants),
                "variants": [self._assistant.card(i, state) for i in variants[:RELATED]],
                "alternatives": [self._assistant.card(i, state)
                                 for i in self._alternatives(row)]}

    def _alternatives(self, row: dict[str, Any]) -> list[int]:
        """Other product lines, closest in price, screen, memory and weight, with the same kind of
        graphics. A spec that is unknown for either laptop counts as a full step apart."""
        steps = (("price_usd", (row["price_usd"] or 0) * 0.25), ("screen_inches", 1.0),
                 ("ram_gb", (row["ram_gb"] or 0) * 0.5), ("weight_kg", 0.4))
        parts, params = [], []
        for name, step in steps:
            if row[name] is None or not step:
                continue
            parts.append(f"coalesce(abs({name} - ?) / ?, 1)")
            params += [row[name], step]
        if not parts:
            return []
        rows = self._con.execute(
            f"SELECT id, family FROM laptops WHERE gpu_type IS ? AND family != ? "
            f"ORDER BY {' + '.join(parts)}, id LIMIT 200",
            [row["gpu_type"], row["family"], *params])
        chosen: dict[str, int] = {}
        for laptop, family in rows:
            chosen.setdefault(family, laptop)
        return list(chosen.values())[:RELATED]
