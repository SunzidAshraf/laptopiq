"""Compare the search methods. Run: python -m laptopiq.search.evaluate"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
from collections.abc import Sequence
from pathlib import Path

from laptopiq.recommend import Recommender
from laptopiq.search import vectors as vec
from laptopiq.search.engine import SearchEngine, _score
from laptopiq.search.query import ParsedQuery, parse

PHRASES = "+ everyday phrases"  # what the chatbot uses
METHODS = {
    "words in reviews": ("review words",),
    "meaning of reviews": ("review meaning",),
    "both, merged": ("review words", "review meaning"),
    "both + words in specs": ("review words", "review meaning", "spec words"),
    PHRASES: ("review words", "review meaning", "spec words"),
}
TOP = 10


def ndcg(relevant: Sequence[bool], possible: int) -> float:
    gain = sum(1 / math.log2(i + 2) for i, good in enumerate(relevant) if good)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(possible, len(relevant))))
    return gain / ideal if ideal else 0.0


def ranked(engine: SearchEngine, query: ParsedQuery, allowed: set[int], use: Sequence[str]
           ) -> list[int]:
    places = engine.rankings(query, allowed, use)
    return sorted(places, key=lambda i: (-_score(places[i]), i))[:TOP]


def opinions(engine: SearchEngine, items: list[dict], title: str) -> None:
    rows = engine._con.execute("SELECT id, coalesce(pros,''), coalesce(cons,'') FROM reviews")
    reviews = {i: (pros, cons) for i, pros, cons in rows}
    # Every laptop is allowed, so methods that find laptops without a review are not favoured.
    allowed = {r[0] for r in engine._con.execute("SELECT id FROM laptops")}
    for wording in ("direct", "reworded"):
        print(f"\n{title}, {wording} wording ({len(items)} requests, top {TOP})")
        print(f"{'':24}precision  nDCG   MRR    criticised")
        by_chance = []
        for name, use in METHODS.items():
            scores = []
            for item in items:
                praised = {i for i, (p, _) in reviews.items() if re.search(item["pros"], p, re.I)}
                blamed = {i for i, (_, c) in reviews.items() if re.search(item["cons"], c, re.I)}
                good = praised - blamed
                by_chance.append(len(good) / len(reviews))
                text = parse(item[wording]).text if name == PHRASES else item[wording]
                found = ranked(engine, ParsedQuery(item[wording], text=text), allowed, use)
                hits = [i in good for i in found] + [False] * (TOP - len(found))
                first = next((1 / (n + 1) for n, hit in enumerate(hits) if hit), 0.0)
                scores.append((sum(hits) / TOP, ndcg(hits, len(good)), first,
                               sum(i in blamed for i in found) / TOP))
            means = [statistics.mean(column) for column in zip(*scores, strict=True)]
            print(f"{name:24}{means[0]:.2f}       {means[1]:.2f}   {means[2]:.2f}   {means[3]:.2f}")
        print(f"{'a random reviewed laptop':24}{statistics.mean(by_chance):.2f}")


def balance(engine: SearchEngine, items: list[dict]) -> None:
    """How much should fit for a use count against the match with the reviews?"""
    con = engine.con
    recommender = Recommender(con)
    reviews = con.execute("SELECT id, coalesce(pros,''), coalesce(cons,'') FROM reviews").fetchall()
    budgets = {"study": 800, "programming": 10**6, "gaming": 1500}
    allowed = {use: {r[0] for r in con.execute("SELECT id FROM laptops WHERE price_usd <= ?",
                                               [cap])}
               for use, cap in budgets.items()}
    print(f"\nOpinion plus a use ({len(items) * 3} requests, top 5): right / average fit")
    for weight in (0, 1, 2, 4):
        line = f"fit counts {weight}x".ljust(24)
        for wording in ("direct", "reworded"):
            right, fit = [], []
            for item in items:
                good = {i for i, p, c in reviews if re.search(item["pros"], p, re.I)
                        and not re.search(item["cons"], c, re.I)}
                for use, ids in allowed.items():
                    text = parse(item[wording]).text
                    places = engine.rankings(ParsedQuery("", text=text), ids)
                    for n, laptop in enumerate(recommender.ranking(use, places), start=1):
                        places[laptop]["fit"] = n
                    top = sorted(places, key=lambda i: (-_score(places[i], weight), i))[:5]
                    right += [i in good for i in top]
                    fit += [recommender.fit(i, use).score for i in top]
            line += f"{wording}: {statistics.mean(right):.2f} / {statistics.mean(fit):.0f}   "
        print(line)


def specs(engine: SearchEngine, items: list[dict]) -> None:
    allowed = {r[0] for r in engine._con.execute("SELECT id FROM laptops")}
    print(f"\nSpec requests ({len(items)}): share of the top {TOP} that meets every condition")
    totals: dict[str, list[float]] = {}
    for item in items:
        truth = {r[0] for r in engine._con.execute(f"SELECT id FROM laptops WHERE {item['sql']}")}
        whole = ParsedQuery(item["query"], text=item["query"])
        lists = {"words only": ranked(engine, whole, allowed, ("spec words",))}
        if engine._specs is not None:
            lists["meaning only"] = ranked(engine, whole, allowed, ("spec meaning",))
        result = engine.search(item["query"], TOP)
        lists["hybrid (LaptopIQ)"] = [hit.id for hit in result.hits]
        if result.total != len(truth):
            print(f"  different count: {item['query']}: {result.total} found, {len(truth)} right")
        for name, found in lists.items():
            share = sum(i in truth for i in found) / max(1, min(TOP, len(found)))
            totals.setdefault(name, []).append(share)
    for name, shares in totals.items():
        print(f"{name:24}{statistics.mean(shares):.0%}")


def speed(engine: SearchEngine, items: list[dict]) -> None:
    requests = [f"{o[w]} under $1500" for o in items for w in ("direct", "reworded")]
    engine.search(requests[0])
    times = sorted(sum(v for k, v in engine.search(r).trace.items() if k.endswith("_ms"))
                   for r in requests * 3)
    print(f"\nTime for a full search: median {statistics.median(times):.0f} ms, "
          f"95% under {times[int(len(times) * 0.95)]:.0f} ms ({len(times)} searches)")


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("../data/processed"))
    parser.add_argument("--queries", type=Path, default=Path("../evaluation/search_queries.json"))
    options = parser.parse_args()
    data = json.loads(options.queries.read_text(encoding="utf-8"))
    for item in data["specs"]:
        assert parse(item["query"]).filters, item["query"]
    engine = SearchEngine.open(options.data)
    if engine._reviews is None:
        parser.error("Run 'python -m laptopiq.search.vectors' first.")
    engine._specs = vec.load(engine._con, options.data, "specs")
    opinions(engine, data["opinions"], "Opinions")
    opinions(engine, data["opinions_new"], "New opinions")
    opinions(engine, data["opinions_everyday"],
             "Everyday wording, known when the phrase list was made")
    opinions(engine, data["opinions_unseen"], "Everyday wording, written after the phrase list")
    balance(engine, data["opinions"] + data["opinions_new"])
    specs(engine, data["specs"])
    speed(engine, data["opinions"])


if __name__ == "__main__":
    main()
