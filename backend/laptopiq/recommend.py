"""Score how well a laptop's specs fit a use, with weights that can be read and changed.

No language model and no review text is involved. An unknown spec earns no points and is reported,
so a laptop is never credited with something the data does not say.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from laptopiq.tiers import cpu_score, gpu_score

PARTS = ("graphics", "processor", "memory", "storage", "lightness", "display", "low price")


@dataclass(frozen=True)
class Profile:
    label: str
    weights: Mapping[str, float]


def _profile(label: str, **weights: float) -> Profile:
    named = {name.replace("_", " "): weight for name, weight in weights.items()}
    if set(named) - set(PARTS) or abs(sum(named.values()) - 1) > 1e-9:
        raise ValueError(f"weights for '{label}' must use known parts and add up to 1")
    return Profile(label, named)


# Choices made for this project. They are opinions, so the page shows them to the user.
PROFILES = {
    "gaming": _profile("gaming", graphics=0.5, processor=0.14, memory=0.12, storage=0.06,
                       low_price=0.18),
    "programming": _profile("programming", processor=0.3, memory=0.28, lightness=0.1,
                            display=0.1, storage=0.07, low_price=0.15),
    "machine learning": _profile("machine learning", graphics=0.42, memory=0.24, processor=0.18,
                                 storage=0.06, low_price=0.1),
    "creative": _profile("editing and design", graphics=0.24, processor=0.22, memory=0.2,
                         display=0.18, storage=0.06, low_price=0.1),
    "study": _profile("study", low_price=0.32, lightness=0.24, processor=0.17, memory=0.15,
                      display=0.12),
    "business": _profile("office work", lightness=0.25, processor=0.25, memory=0.2,
                         low_price=0.18, display=0.12),
    "travel": _profile("travel", lightness=0.5, processor=0.14, memory=0.1, display=0.08,
                       low_price=0.18),
    "everyday": _profile("everyday use", low_price=0.42, processor=0.18, memory=0.15,
                         display=0.15, lightness=0.1),
    "general": _profile("general use", processor=0.24, memory=0.2, low_price=0.24,
                        display=0.12, lightness=0.1, storage=0.1),
}
_COLUMNS = ("id, price_usd, cpu_name, cpu_family, intel_generation, gpu, gpu_type, ram_gb, "
            "storage_gb, screen_inches, resolution_height, panel_type, weight_kg")
_PANEL = {"OLED": 1.0, "Mini-LED": 1.0, "IPS": 0.7, "VA": 0.5, "TN": 0.0}


@dataclass(frozen=True)
class Fit:
    score: int  # 0 to 100
    use: str
    label: str
    parts: dict[str, int | None]  # points out of 100 for each part, None when unknown
    weights: dict[str, int]  # percent


def _parts(data: pd.DataFrame) -> pd.DataFrame:
    """Every part from 0 to 1, or missing. Log scales, because more RAM matters less and less."""
    result = pd.DataFrame(index=data["id"])

    def put(name: str, values: object) -> None:
        result[name] = np.clip(np.asarray(values, dtype=float), 0, 1)

    rows = data.astype(object).where(data.notna(), None)
    put("graphics", [np.nan if (s := gpu_score(g, t, f)) is None else s / 100 for g, t, f in
                     zip(rows["gpu"], rows["gpu_type"], rows["cpu_family"], strict=True)])
    put("processor", [np.nan if (s := cpu_score(n, f, g)) is None else s / 100 for n, f, g in
                      zip(rows["cpu_name"], rows["cpu_family"], rows["intel_generation"],
                          strict=True)])
    put("memory", np.log2(data["ram_gb"] / 4) / 3)  # 4 GB: 0, 32 GB: 1
    put("storage", np.log2(data["storage_gb"] / 128) / 3)  # 128 GB: 0, 1 TB: 1
    put("lightness", (2.6 - data["weight_kg"]) / 1.5)  # 2.6 kg: 0, 1.1 kg: 1
    sharp = np.clip((data["resolution_height"] - 768) / (1600 - 768), 0, 1)
    put("display", 0.6 * sharp + 0.4 * data["panel_type"].map(_PANEL).fillna(0.4))
    put("low price", 1 - np.log(data["price_usd"] / 300) / np.log(10))  # $300: 1, $3,000: 0
    return result


# Out of 100. Below this, a laptop is called a weak choice when the use depends on that part.
WEAK_PART = 35


class Recommender:
    def __init__(self, con: sqlite3.Connection, distrust_price: Iterable[int] = ()) -> None:
        """Laptops in `distrust_price` earn nothing for being cheap."""
        parts = _parts(pd.read_sql_query(f"SELECT {_COLUMNS} FROM laptops ORDER BY id", con))
        self._ids = parts.index.to_numpy()
        self._row = {int(i): n for n, i in enumerate(self._ids)}
        self._parts = parts[list(PARTS)].to_numpy(copy=True)
        for laptop in distrust_price:
            self._parts[self._row[laptop], PARTS.index("low price")] = np.nan

    def _weights(self, use: str, ignore_price: bool) -> dict[str, float]:
        weights = dict(PROFILES[use].weights)
        if ignore_price and weights.pop("low price", 0):
            total = sum(weights.values())
            weights = {name: weight / total for name, weight in weights.items()}
        return weights

    def ranking(self, use: str, allowed: Iterable[int], ignore_price: bool = False) -> list[int]:
        weights = self._weights(use, ignore_price)
        vector = np.array([weights.get(name, 0.0) for name in PARTS])
        rows = np.array(sorted(self._row[i] for i in allowed), dtype=int)
        if not len(rows):
            return []
        scores = np.nan_to_num(self._parts[rows]) @ vector
        return [int(i) for i in self._ids[rows[np.argsort(-scores, kind="stable")]]]

    def unsuited(self, use: str, allowed: Iterable[int]) -> set[int]:
        """Laptops that lack the one part a use depends on, such as graphics for gaming."""
        main, weight = max(((n, w) for n, w in PROFILES[use].weights.items() if n != "low price"),
                           key=lambda item: item[1])
        if weight < 0.4:  # no single part decides
            return set()
        column = PARTS.index(main)
        return {i for i in allowed
                if not self._parts[self._row[i], column] >= WEAK_PART / 100}  # also when unknown

    def part(self, laptop: int, name: str) -> float | None:
        value = self._parts[self._row[laptop], PARTS.index(name)]
        return None if np.isnan(value) else round(100 * float(value))

    def fit(self, laptop: int, use: str, ignore_price: bool = False) -> Fit:
        weights = self._weights(use, ignore_price)
        values = dict(zip(PARTS, self._parts[self._row[laptop]], strict=True))
        score = sum(np.nan_to_num(values[name]) * weight for name, weight in weights.items())
        ordered = sorted(weights, key=lambda name: -weights[name])
        return Fit(
            round(100 * score), use, PROFILES[use].label,
            {n: None if np.isnan(values[n]) else round(100 * values[n]) for n in ordered},
            {n: round(100 * weights[n]) for n in ordered})
