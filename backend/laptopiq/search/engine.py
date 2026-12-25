"""Hybrid search: exact filters first, then text rankings inside what is left.

This finds laptops that match a request. It does not judge which one is best to buy; that is the
job of the recommendation engine.
"""

from __future__ import annotations

import re
import sqlite3
import time
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from laptopiq.search import vectors as vec
from laptopiq.search.filters import Filter, Relaxation, matching, nearest, relaxations
from laptopiq.search.query import ParsedQuery, Preference, parse

RANK_CONSTANT = 60  # the usual value for reciprocal rank fusion
DEPTH = 100  # how far down each ranking counts
# Below this closeness, a review is probably about something else. The 44 test requests all scored
# above it, but so did some nonsense, so it triggers a warning and never hides results.
WEAK_MATCH = 0.55
RANKINGS = ("review words", "review meaning", "spec words", "preferences")


@dataclass(frozen=True)
class Hit:
    id: int
    brand: str
    model: str
    family: str
    price_usd: float | None
    has_own_review: bool
    score: float
    found_by: dict[str, int]  # ranking name -> position, starting at 1
    praise: tuple[str, ...] = ()  # points from this laptop's own review that mention the request
    similar_models: int = 0  # other matches from the same product line, not shown
    misses: Filter | None = None  # set only for the nearest options


@dataclass
class SearchResult:
    query: ParsedQuery
    hits: list[Hit] = field(default_factory=list)
    total: int = 0  # laptops that pass every filter
    unknown: int = 0  # laptops left out only because a filtered spec is not known
    ordered_by: str = ""
    nearest: list[Hit] = field(default_factory=list)
    relaxations: list[Relaxation] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    reviewed: int | None = None  # how many of them have a review; only set when text is searched
    loose: bool = False  # no review is close to the text
    trace: dict[str, float | int | str] = field(default_factory=dict)


def fuse(rankings: Iterable[tuple[str, Sequence[int]]]) -> dict[int, dict[str, int]]:
    """Positions of every laptop in every ranking it appears in."""
    places: dict[int, dict[str, int]] = {}
    for name, ranking in rankings:
        for position, laptop in enumerate(ranking[:DEPTH], start=1):
            places.setdefault(laptop, {})[name] = position
    return places


def _score(places: dict[str, int], fit_weight: float = 1.0) -> float:
    return sum((fit_weight if name == "fit" else 1) / (RANK_CONSTANT + position)
               for name, position in places.items())


def _fts_query(text: str, every_word: bool) -> str:
    """Quote every word, so characters such as - or * cannot act as search commands."""
    words = [w for w in re.findall(r"\w+", text.lower()) if len(w) > 1 and w not in {"not", "no"}]
    joiner = " AND " if every_word else " OR "
    return joiner.join(f'"{word}"' for word in dict.fromkeys(words))


class SearchEngine:
    """Reads the database only. Works without vectors, using words alone."""

    def __init__(self, con: sqlite3.Connection, embedder: vec.Embedder | None = None,
                 reviews: vec.Vectors | None = None, specs: vec.Vectors | None = None) -> None:
        self._con = con
        self._embedder = embedder
        self._reviews = reviews
        self._specs = specs
        # Kept in memory, because every search counts similar models among thousands of matches.
        self._family = dict(con.execute("SELECT id, family FROM laptops").fetchall())
        self._reviewed = {r[0] for r in con.execute("SELECT id FROM reviews")}

    @classmethod
    def open(cls, folder: Path, meaning: bool = True) -> SearchEngine:
        database = (folder / "laptopiq.db").resolve()
        con = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, check_same_thread=False)
        con.execute("PRAGMA cache_size = -32000")  # 32 MB, enough for the whole laptop table
        reviews = vec.load(con, folder, "reviews") if meaning else None
        return cls(con, vec.FastEmbedder() if reviews else None, reviews)

    @property
    def con(self) -> sqlite3.Connection:
        return self._con

    @property
    def meaning_on(self) -> bool:
        return self._reviews is not None and self._embedder is not None

    def _by_words(self, table: str, text: str, allowed: set[int],
                  every_word: bool) -> list[int]:
        query = _fts_query(text, every_word)
        if not query:
            return []
        rows = self._con.execute(
            f"SELECT rowid FROM {table} WHERE {table} MATCH ? ORDER BY rank, rowid", [query])
        return [r[0] for r in rows if r[0] in allowed][:DEPTH]

    def _by_meaning(self, vectors: vec.Vectors, question: np.ndarray, allowed: set[int]
                    ) -> list[int]:
        order = np.argsort(-vectors.closeness(question), kind="stable")
        found: list[int] = []
        for laptop in vectors.ids[order]:
            if int(laptop) in allowed:
                found.append(int(laptop))
                if len(found) == DEPTH:
                    break
        return found

    def _by_preferences(self, wishes: Sequence[Preference], allowed: set[int]) -> dict[int, int]:
        """Laptops meeting the most wishes share position 1, and so on. Unknown counts as no."""
        met: Counter[int] = Counter()
        for wish in wishes:
            if wish.op not in ("<=", ">="):
                raise ValueError(f"unsupported preference: {wish.op}")
            checked = Filter(wish.field, wish.op, wish.value)  # also checks the column name
            clause, params = checked.sql()
            met.update(r[0] for r in self._con.execute(
                f"SELECT id FROM laptops WHERE {clause}", params) if r[0] in allowed)
        return {laptop: len(wishes) - count + 1 for laptop, count in met.items()}

    def rankings(self, query: ParsedQuery, allowed: set[int], use: Sequence[str] = RANKINGS
                 ) -> dict[int, dict[str, int]]:
        lists: list[tuple[str, Sequence[int]]] = []
        if query.text:
            meaning = self._embedder is not None and any("meaning" in name for name in use)
            for name, table in (("review words", "reviews_fts"), ("spec words", "laptops_fts")):
                if name in use:
                    # Matching one word of several is weak evidence, so it counts only when
                    # there is no meaning search to do that job.
                    found = self._by_words(table, query.text, allowed, True)
                    if not found and not meaning:
                        found = self._by_words(table, query.text, allowed, False)
                    lists.append((name, found))
            question = None
            for name, vectors in (("review meaning", self._reviews), ("spec meaning", self._specs)):
                if name in use and vectors is not None and self._embedder is not None:
                    question = self._embedder.question(query.text) if question is None else question
                    lists.append((name, self._by_meaning(vectors, question, allowed)))
        places = fuse(lists)
        if query.preferences and "preferences" in use:
            wishes = self._by_preferences(query.preferences, allowed)
            # With text, wishes only re-order what the text found. Alone, they decide the order.
            for laptop, position in wishes.items():
                if laptop in places or not lists:
                    places.setdefault(laptop, {})["preferences"] = position
        return places

    def _hits(self, ids: Sequence[int], places: dict[int, dict[str, int]], limit: int, text: str,
              one_per_family: bool, skip: frozenset[str] = frozenset()) -> list[Hit]:
        families = Counter(self._family[laptop] for laptop in ids)
        chosen: list[int] = []
        shown = set(skip)
        for laptop in ids:
            if self._family[laptop] in shown and (one_per_family or self._family[laptop] in skip):
                continue
            shown.add(self._family[laptop])
            chosen.append(laptop)
            if len(chosen) == limit:
                break
        rows = {row[0]: row for row in self._con.execute(
            "SELECT id, brand, model, price_usd FROM laptops "
            f"WHERE id IN ({', '.join('?' * len(chosen))})", chosen)}
        hits = []
        for laptop in chosen:
            _, brand, model, price = rows[laptop]
            line, reviewed = self._family[laptop], laptop in self._reviewed
            found = places.get(laptop, {})
            hits.append(Hit(laptop, brand, model, line, price, reviewed, _score(found), found,
                            self._praise(laptop, text) if reviewed and text else (),
                            families[line] - 1))
        return hits

    def _praise(self, laptop: int, text: str) -> tuple[str, ...]:
        """Points from the review that share a word with the request, copied word for word."""
        row = self._con.execute("SELECT pros FROM reviews WHERE id = ?", [laptop]).fetchone()
        words = [w[:5] for w in re.findall(r"[a-z]{4,}", text.lower())]
        points = [p.strip() for p in (row[0] or "").split("|")] if row else []
        return tuple(p for p in points if any(w in p.lower() for w in words))[:3]

    def search(self, request: str | ParsedQuery, limit: int = 10, one_per_family: bool = True,
               prefer: Callable[[set[int]], Sequence[int]] | None = None,
               by_price: bool = False, skip_families: Iterable[str] = (),
               allow_empty: bool = False, fit_weight: float = 1.0,
               unsuited: Callable[[set[int]], set[int]] | None = None) -> SearchResult:
        """`prefer` adds one more ranking, of what the text found or of all that pass.
        `unsuited` names laptops that come after all others, such as those too weak for games."""
        start = time.perf_counter()
        query = parse(request) if isinstance(request, str) else request
        result = SearchResult(query, notes=list(query.notes))
        if not (allow_empty or query.filters or query.preferences or query.text):
            result.notes.append("Describe the laptop you need, such as '14 inch under $800'.")
            return result
        parsed = time.perf_counter()
        found = matching(self._con, query.filters)
        result.total, result.unknown = len(found.ids), found.unknown
        filtered = time.perf_counter()
        if found.ids:
            allowed = set(found.ids)
            places = self.rankings(query, allowed)
            order: Sequence[int]
            if by_price or not (places or prefer):
                order = self._by_price(set(places) or allowed)
                result.ordered_by = "price, lowest first"
            elif prefer and not places:
                order = prefer(allowed)  # nothing to merge with
                places = {laptop: {"fit": n} for n, laptop in enumerate(order, start=1)}
                result.ordered_by = "fit"
            else:
                if prefer:
                    # Someone who asks for 'quiet' should not get a laptop nobody has reviewed.
                    # With wishes only, every laptop that passes the filters stays in.
                    pool = set(places) if query.text else allowed
                    for position, laptop in enumerate(prefer(pool), start=1):
                        places.setdefault(laptop, {})["fit"] = position
                late = unsuited(set(places)) if unsuited else set()
                order = sorted(places, key=lambda i: (i in late, -_score(places[i], fit_weight), i))
                result.ordered_by = "match with your words"
            result.hits = self._hits(order, places, limit, query.text, one_per_family,
                                     frozenset(skip_families))
            self._explain(result, places, allowed)
        elif query.contradictory:
            result.unknown = 0
        else:
            result.relaxations = relaxations(self._con, query.filters)
            result.nearest = self._nearest(query.filters)
        end = time.perf_counter()
        result.trace = {
            "read_ms": round((parsed - start) * 1000, 2),
            "filter_ms": round((filtered - parsed) * 1000, 2),
            "rank_ms": round((end - filtered) * 1000, 2),
            "meaning_search": "on" if self._reviews is not None else "off",
        }
        return result

    def _by_price(self, allowed: set[int]) -> list[int]:
        rows = self._con.execute("SELECT id FROM laptops ORDER BY price_usd IS NULL, price_usd, id")
        return [r[0] for r in rows if r[0] in allowed]

    def _nearest(self, filters: Sequence[Filter]) -> list[Hit]:
        missed = dict(nearest(self._con, filters))
        return [Hit(h.id, h.brand, h.model, h.family, h.price_usd, h.has_own_review, 0.0, {},
                    misses=missed[h.id])
                for h in self._hits(list(missed), {}, len(missed), "", False)]

    def _explain(self, result: SearchResult, places: dict[int, dict[str, int]],
                 allowed: set[int]) -> None:
        text = result.query.text
        if not text:
            return
        if not places:
            result.notes.append(
                f"Nothing matched the words '{text}', so only the filters were used.")
            return
        by_word = any(name.endswith("words") for found in places.values() for name in found)
        if not by_word and self._reviews is not None and self._embedder is not None:
            if self._reviews.closeness(self._embedder.question(text)).max() < WEAK_MATCH:
                result.loose = True
                result.notes.append(
                    f"No review clearly talks about '{text}', so these are loose matches.")
        count = len(self._reviewed & allowed)
        result.reviewed = count
        result.notes.append(
            f"{count:,} of the {result.total:,} matching laptops have a review. Opinions such as "
            "noise or comfort are only known for those.")
