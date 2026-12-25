"""Try the search: python -m laptopiq.search "quiet 14 inch laptop under $1000" """

from __future__ import annotations

import sys
from pathlib import Path

from laptopiq.search.engine import Hit, SearchEngine


def line(hit: Hit) -> str:
    price = f"${hit.price_usd:,.0f}" if hit.price_usd else "price unknown"
    more = f" (+{hit.similar_models} similar)" if hit.similar_models else ""
    return f"{hit.model} | {price}{more}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    request = " ".join(sys.argv[1:]).strip()
    if not request:
        sys.exit(__doc__)
    result = SearchEngine.open(Path("../data/processed")).search(request, limit=5)
    print("Filters:", ", ".join(f.label for f in result.query.filters) or "none")
    print("Wishes: ", ", ".join(p.name for p in result.query.preferences) or "none")
    print("Words:  ", result.query.text or "none")
    print(f"{result.total:,} match. {result.unknown:,} more left out because a spec is unknown.")
    for hit in result.hits:
        print(" -", line(hit), "| review:", "; ".join(hit.praise) or "-")
    for relaxed in result.relaxations:
        print(f"Without '{relaxed.dropped.label}': {relaxed.count:,} laptops")
    for hit in result.nearest:
        print(" ~", line(hit), "| misses:", hit.misses.label if hit.misses else "")
    for note in result.notes:
        print("Note:", note)
    print(result.trace)


if __name__ == "__main__":
    main()
