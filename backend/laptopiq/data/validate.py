"""Data contract: the build stops here if the catalogue is not safe to use."""

from __future__ import annotations

import pandas as pd

REQUIRED = ("id", "source", "brand", "model", "cpu", "cpu_name", "family", "description",
            "has_own_review")

RANGES = {
    "price_usd": (50, 15_000), "ram_gb": (1, 256), "storage_gb": (8, 16_384),
    "screen_inches": (5, 20), "weight_kg": (0.4, 6), "battery_wh": (10, 120),
    "brightness_nits": (100, 2_000), "refresh_hz": (48, 500), "gpu_vram_gb": (0.25, 24),
    "cpu_cores": (1, 32), "intel_generation": (1, 15), "resolution_width": (720, 4_000),
}

ALLOWED = {
    "source": {"notebookcheck", "kaggle"},
    "gpu_type": {"dedicated", "integrated"},
    "panel_type": {"OLED", "Mini-LED", "IPS", "TN", "VA"},
    "os": {"windows", "macos", "chromeos", "linux", "dos", "android", "eshell"},
}

STATUS_OF = {
    "price_status": "price_usd", "ram_status": "ram_gb", "storage_status": "storage_gb",
    "brightness_status": "brightness_nits", "battery_status": "battery_wh",
    "weight_status": "weight_kg", "dimensions_status": "dimension_height_mm",
    "os_status": "os",
}

# Share of laptops that must have a value. Well below today's coverage, so only a real
# parsing regression trips them.
COVERAGE_FLOORS = {
    "price_usd": 0.98, "ram_gb": 0.99, "storage_gb": 0.96, "screen_inches": 0.98,
    "weight_kg": 0.96, "cpu_maker": 0.98, "cpu_family": 0.95, "gpu_type": 0.85, "os": 0.98,
}


class DataContractError(ValueError):
    """Raised with every violation found, not only the first."""


def validate(
    laptops: pd.DataFrame, reviews: pd.DataFrame, floors: dict[str, float] = COVERAGE_FLOORS
) -> None:
    errors: list[str] = []

    def check(bad: pd.Series, message: str) -> None:
        if bad.any():
            ids = laptops["id"][bad].tolist()[:5]
            errors.append(f"{message}: {int(bad.sum())} rows, for example ids {ids}")

    if laptops.empty:
        raise DataContractError("catalogue is empty")
    check(laptops["id"].duplicated(), "duplicate id")
    for c in REQUIRED:
        blank = laptops[c].isna() | (laptops[c].astype(str).str.strip() == "")
        check(blank, f"{c} is missing")
    for c, (low, high) in RANGES.items():
        check(laptops[c].notna() & ~laptops[c].between(low, high).fillna(False).astype(bool),
              f"{c} outside {low}-{high}")
    for c, allowed in ALLOWED.items():
        check(laptops[c].notna() & ~laptops[c].isin(allowed), f"{c} has an unexpected value")
    for status, value in STATUS_OF.items():
        check(laptops[status].isna() != laptops[value].isna(), f"{status} disagrees with {value}")
    check((laptops["brand"] == "Apple") != (laptops["os"] == "macos"), "macOS on a non-Apple brand")
    check((laptops["cpu_maker"] == "AMD") & laptops["gpu"].str.contains("Intel", na=False),
          "AMD processor with Intel graphics")

    for c, floor in floors.items():
        if (share := laptops[c].notna().mean()) < floor:
            errors.append(f"{c} coverage {share:.1%} is below {floor:.0%}")

    if reviews["id"].duplicated().any():
        errors.append("duplicate review id")
    if set(reviews["id"]) != set(laptops.loc[laptops["has_own_review"], "id"]):
        errors.append("reviews do not match laptops marked has_own_review")

    if errors:
        raise DataContractError("data contract failed:\n- " + "\n- ".join(errors))
