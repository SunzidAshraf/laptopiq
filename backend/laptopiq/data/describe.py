"""Search text and variant grouping, derived only from verified specs."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any

import pandas as pd

# (trait, column, test). Thresholds are project choices, not industry definitions.
# Traits state facts about specs. Judgements such as "good for gaming" belong to the
# recommendation engine, where they can be configured and explained.
TRAITS: tuple[tuple[str, str, Callable[[Any], bool]], ...] = (
    ("lightweight and portable", "weight_kg", lambda v: v <= 1.4),
    ("heavy", "weight_kg", lambda v: v >= 2.5),
    ("compact screen", "screen_inches", lambda v: v <= 13.6),
    ("large screen", "screen_inches", lambda v: v >= 17),
    ("dedicated graphics card", "gpu_type", lambda v: v == "dedicated"),
    ("integrated graphics", "gpu_type", lambda v: v == "integrated"),
    ("high refresh rate display", "refresh_hz", lambda v: v >= 120),
    ("high resolution display", "resolution_height", lambda v: v >= 1400),
    ("touchscreen", "touchscreen", lambda v: v is True or v == 1),
    ("large memory", "ram_gb", lambda v: v >= 32),
    ("large storage", "storage_gb", lambda v: v >= 1024),
    ("large battery", "battery_wh", lambda v: v >= 70),
)

OS_NAMES = {
    "windows": "Windows", "macos": "macOS", "chromeos": "ChromeOS", "linux": "Linux",
    "dos": "DOS (no Windows included)", "android": "Android", "eshell": "no operating system",
}


def _known(row: Mapping[str, Any], column: str) -> Any | None:
    value = row.get(column)
    return None if value is None or pd.isna(value) else value


def traits(row: Mapping[str, Any]) -> list[str]:
    """Traits whose spec is known and passes its test. Unknown specs give no trait."""
    return [
        name for name, column, test in TRAITS
        if (value := _known(row, column)) is not None and test(value)
    ]


def describe(row: Mapping[str, Any]) -> str:
    """One paragraph for search. Unknown specs are left out, never mentioned or guessed."""
    screen = _known(row, "screen_inches")
    parts = [f"{row['model']}: {f'{screen:g}-inch ' if screen else ''}laptop by {row['brand']}."]
    parts.append(f"Processor: {row['cpu_name']}.")
    if gpu := _known(row, "gpu"):
        vram = _known(row, "gpu_vram_gb")
        parts.append(f"Graphics: {gpu}{f' with {vram:g} GB video memory' if vram else ''}.")
    if ram := _known(row, "ram_gb"):
        parts.append(f"Memory: {ram:g} GB RAM.")
    if storage := _known(row, "storage_gb"):
        size = f"{storage / 1024:g} TB" if storage % 1024 == 0 else f"{storage:g} GB"
        parts.append(f"Storage: {size}.")
    display = []
    if panel := _known(row, "panel_type"):
        display.append(panel)
    if width := _known(row, "resolution_width"):
        display.append(f"{width} x {row['resolution_height']}")
    if hz := _known(row, "refresh_hz"):
        display.append(f"{hz} Hz")
    if display:
        parts.append(f"Display: {', '.join(display)}.")
    if weight := _known(row, "weight_kg"):
        parts.append(f"Weight: {weight:g} kg.")
    if battery := _known(row, "battery_wh"):
        parts.append(f"Battery: {battery:g} Wh.")
    if os := _known(row, "os"):
        parts.append(f"Operating system: {OS_NAMES.get(os, os)}.")
    if found := traits(row):
        parts.append(f"Traits: {', '.join(found)}.")
    return " ".join(parts)


def family(model: str) -> str:
    """Product line without variant codes, used to avoid five near-identical results.

    'Asus VivoBook Go 15 OLED (E1504FA-LK545WS)' -> 'Asus VivoBook Go 15 OLED'
    'HP Victus 15-fb0122AX (81H56PA)'            -> 'HP Victus 15'
    """
    name = re.sub(r"\([^)]*\)?", " ", model)
    kept: list[str] = []
    for token in re.split(r"[\s,]+", name):
        # HP style: the screen size is glued to the variant code.
        if m := re.fullmatch(r"(\d{2}[a-z]?)-[a-z]{1,2}\d+\w*", token, re.I):
            token = m[1]
        is_code = len(token) >= 5 and re.search(r"[A-Za-z]", token) and (
            len(re.findall(r"\d", token)) >= 3
        )
        if token and not is_code and (not kept or kept[-1].casefold() != token.casefold()):
            kept.append(token)
    line = re.sub(r"\b(\S+(?: \S+)?) \1\b", r"\1", " ".join(kept))  # '14X OLED 14X OLED'
    # A name made only of codes has no usable line name; keep it whole.
    return line if len(kept) >= 2 else model
