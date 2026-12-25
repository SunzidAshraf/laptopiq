"""Build the clean laptop catalogue from the original imputed CSV.

    python -m laptopiq.data.build --input path/to/imputed_dataset.csv

The input mixes real and KNN-imputed values without marking them. This step re-reads the raw
text columns, drops values that are provably imputed, and labels the rest:

    observed         stated in this laptop's own text, or its source column had no gaps
    recovered        taken from another raw column of the same laptop
    likely_observed  almost certainly original, but a few could be undetected imputations
    conflicting      the source states two different values; the lower one is used
    at_least         more than one drive is listed; this is the size of the first
    (null)           unknown; never filled in
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from laptopiq.data import parsers as p
from laptopiq.data.database import write_database
from laptopiq.data.describe import describe, family
from laptopiq.data.validate import validate

KAGGLE_ID_START = 411_111
OBSERVED, RECOVERED, LIKELY = "observed", "recovered", "likely_observed"
CONFLICTING, AT_LEAST = "conflicting", "at_least"

# Plausible laptop sizes in mm; outside this the source mixed up units or axis order.
DIMENSION_RANGES = {
    "dimension_height_mm": (5, 65),
    "dimension_width_mm": (150, 480),
    "dimension_depth_mm": (100, 400),
}


def has_denormalisation_noise(raw: pd.Series) -> pd.Series:
    """True for values like 1.4100000000000001.

    Imputed numbers were min-max scaled and scaled back, which leaves floating-point noise
    that source values never have. It catches only some imputations: many round-trip cleanly.
    """
    decimals = raw.fillna("").str.extract(r"\.(\d+)")[0].fillna("").str.rstrip("0")
    return decimals.str.len() > 6


def _split_pairs(pairs: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Split a series of (a, b) tuples into two numeric series; missing tuples become null."""
    frame = pd.DataFrame(
        [v if isinstance(v, tuple) else (None, None) for v in pairs], index=pairs.index,
        columns=["a", "b"],
    )
    return pd.to_numeric(frame["a"]), pd.to_numeric(frame["b"])


def _status(values: pd.Series, label: str | pd.Series) -> pd.Series:
    labels = label if isinstance(label, pd.Series) else pd.Series(label, index=values.index)
    return labels.where(values.notna())


def _canonical_brands(brand: pd.Series) -> pd.Series:
    """Merge spellings that differ only by case, keeping the most common one."""
    brand = brand.str.strip()
    best = brand.groupby(brand.str.casefold()).agg(lambda s: s.value_counts().index[0])
    return brand.str.casefold().map(best)


def build(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """Return (laptops, reviews, removed, report). `raw` must be read with dtype=str."""
    raw = raw.reset_index(drop=True)
    ids = raw["id"].astype(int)
    kaggle = ids >= KAGGLE_ID_START
    nbc = ~kaggle
    source = kaggle.map({True: "kaggle", False: "notebookcheck"})
    report: dict = {"input_rows": len(raw), "dropped_as_imputed": {}, "conflicts_text_wins": {}}
    dropped = report["dropped_as_imputed"]

    out = pd.DataFrame({"id": ids, "source": source})
    out["brand"] = _canonical_brands(raw["brand"])
    out["model"] = raw["model"].str.replace(r"\s+", " ", regex=True).str.strip()

    # Price: imputed ones are only detectable through floating-point noise.
    noisy = has_denormalisation_noise(raw["price_usd"])
    out["price_usd"] = raw["price_usd"].astype(float).mask(noisy)
    out["price_status"] = _status(out["price_usd"], LIKELY)
    dropped["price_usd"] = int(noisy.sum())

    # CPU
    out["cpu"] = raw["cpu_full"].str.replace(r"\s+", " ", regex=True).str.strip()
    out["cpu_name"] = raw["cpu_full"].map(p.cpu_name)
    out["cpu_maker"] = raw["cpu_full"].map(p.cpu_maker)
    out["cpu_family"] = raw["cpu_full"].map(p.cpu_family)
    out["intel_generation"] = raw["cpu_full"].map(p.intel_core_generation).astype("Int64")
    out["cpu_cores"] = raw["cpu_full"].map(p.cpu_cores).astype("Int64")

    # GPU, and the system RAM that was appended to Kaggle GPU names
    split = raw["gpu_full"].map(p.split_kaggle_gpu)
    gpu_text = raw["gpu_full"].where(nbc, split.str[0])
    capacity = pd.to_numeric(split.str[1]).where(kaggle)
    out["gpu"] = gpu_text.map(p.clean_gpu_name, na_action="ignore")
    out["gpu_type"] = out["gpu"].map(p.gpu_type, na_action="ignore")
    out["gpu_vram_gb"] = raw["gpu_full"].where(nbc).map(p.gpu_vram_gb, na_action="ignore")

    # An AMD processor cannot have Intel graphics, so the listing's GPU is wrong.
    impossible = (out["cpu_maker"] == "AMD") & out["gpu"].str.contains("Intel", na=False)
    out.loc[impossible, ["gpu", "gpu_type"]] = None
    report["gpu_contradicts_cpu"] = int(impossible.sum())
    # No laptop GPU in this period has more than 24 GB; larger values are system RAM.
    out["gpu_vram_gb"] = out["gpu_vram_gb"].where(out["gpu_vram_gb"] <= 24)

    # RAM
    from_text = pd.to_numeric(raw["ram_full"].map(p.ram_gb, na_action="ignore"))
    conflict = from_text.notna() & capacity.notna() & (from_text != capacity)
    out["ram_gb"] = pd.concat([from_text, capacity], axis=1).min(axis=1)
    ram_label = from_text.notna().map({True: OBSERVED, False: RECOVERED})
    out["ram_status"] = _status(out["ram_gb"], ram_label.mask(conflict, CONFLICTING))
    report["ram_conflicts_lower_value_used"] = int(conflict.sum())
    imputed_ram = raw["ram_capacity_gb"].astype(float)
    recovered = from_text.isna() & capacity.notna()
    report["ram_recovered"] = int(recovered.sum())
    report["ram_recovered_where_imputation_was_wrong"] = int(
        (recovered & (imputed_ram != capacity)).sum()
    )

    # Storage: a value in the other source's format can only be a copied (imputed) one.
    kaggle_format = raw["storage"].map(p.is_kaggle_storage)
    foreign = kaggle_format != kaggle
    pair = raw["storage"].where(kaggle & ~foreign).map(p.kaggle_storage, na_action="ignore")
    out["ssd_gb"], out["hdd_gb"] = _split_pairs(pair)
    nbc_total = raw["storage"].where(nbc & ~foreign).map(p.nbc_storage_gb, na_action="ignore")
    out["storage_gb"] = (
        out[["ssd_gb", "hdd_gb"]].sum(axis=1, min_count=1).fillna(pd.to_numeric(nbc_total))
    )
    second = nbc & raw["storage"].map(p.has_second_drive)
    out["storage_status"] = _status(
        out["storage_gb"], second.map({True: AT_LEAST, False: LIKELY})
    )
    dropped["storage"] = int(foreign.sum())

    # Display: the panel text is original for every row, so it overrides the numeric columns.
    text = raw["display_full"]
    out["screen_inches"] = pd.to_numeric(text.map(p.screen_inches))
    width, height = _split_pairs(text.map(p.resolution))
    out["resolution_width"] = width.astype("Int64")
    out["resolution_height"] = height.astype("Int64")
    out["refresh_hz"] = text.map(p.refresh_hz).astype("Int64")
    out["panel_type"] = text.map(p.panel_type)
    out["touchscreen"] = pd.array(
        [p.touchscreen(t, s) for t, s in zip(text, source, strict=True)], dtype="boolean"
    )
    old_size = raw["display_size_inches"].astype(float)
    report["conflicts_text_wins"]["screen_inches"] = int(
        ((out["screen_inches"] - old_size).abs() > 0.05).sum()
    )

    # Brightness: measured for Notebookcheck, mostly imputed for Kaggle unless in the text.
    stated = pd.to_numeric(text.map(p.brightness_nits))
    measured = raw["display_brightness_nits"].astype(float).where(nbc)
    out["brightness_nits"] = measured.fillna(stated)
    out["brightness_status"] = _status(
        out["brightness_nits"], nbc.map({True: LIKELY, False: OBSERVED})
    )
    dropped["brightness_nits"] = int((kaggle & stated.isna()).sum())

    # Battery: Kaggle never states Wh, so a Wh value there was copied from another laptop.
    wh = pd.to_numeric(raw["battery"].map(p.battery_wh))
    out["battery_wh"] = wh.where(nbc)
    out["battery_status"] = _status(out["battery_wh"], LIKELY)
    dropped["battery_wh"] = int((kaggle & wh.notna()).sum())

    # Weight and dimensions had no gaps in Notebookcheck.
    noisy = has_denormalisation_noise(raw["weight_kg"])
    weight = raw["weight_kg"].astype(float)
    # Listings of small laptops at about 3 kg are typos; lab-weighed rugged ones are real.
    too_heavy = kaggle & (out["screen_inches"] <= 14.5) & (weight > 2.6)
    out["weight_kg"] = weight.mask(noisy | too_heavy)
    report["weight_implausible"] = int(too_heavy.sum())
    out["weight_status"] = _status(out["weight_kg"], nbc.map({True: OBSERVED, False: LIKELY}))
    dropped["weight_kg"] = int(noisy.sum())

    cols = list(DIMENSION_RANGES)
    dims = raw[cols].astype(float)
    noisy = pd.concat([has_denormalisation_noise(raw[c]) for c in cols], axis=1).any(axis=1)
    bad = ~pd.concat(
        [dims[c].between(*limits) for c, limits in DIMENSION_RANGES.items()], axis=1
    ).all(axis=1)
    out[cols] = dims.mask(noisy | bad)
    out["dimensions_status"] = _status(out[cols[0]], nbc.map({True: OBSERVED, False: LIKELY}))
    dropped["dimensions"] = int(noisy.sum())
    report["dimensions_implausible"] = int((bad & ~noisy).sum())

    # Kaggle had no OS gaps; Notebookcheck had 65, filled in without a trace.
    out["os"] = raw["os"]
    out["os_status"] = _status(out["os"], kaggle.map({True: OBSERVED, False: LIKELY}))
    out["connectivity"] = raw["connectivity"]
    foreign_camera = raw["camera"].str.startswith("Webcam:", na=False) & kaggle
    out["camera"] = raw["camera"].mask(foreign_camera)
    dropped["camera"] = int(foreign_camera.sum())
    out["extras"] = raw["extras"]

    # Editorial text: only Notebookcheck laptops have their own.
    text_cols = ["summary", "pros", "cons", "review"]
    has_text = raw["review"].notna()
    out["has_own_review"] = nbc & has_text
    out["family"] = out["model"].map(family)
    out["description"] = [describe(row) for row in out.to_dict("records")]
    dropped["review_text"] = int((kaggle & has_text).sum())

    # Merge listings of the same model with the same RAM and storage.
    key = pd.DataFrame({
        "model": out["model"].str.casefold(), "ram": out["ram_gb"], "storage": out["storage_gb"],
    })
    usable = key.notna().all(axis=1)
    order = out.assign(_k=~out["has_own_review"]).sort_values(["_k", "id"]).index
    ranked = key.loc[order][usable.loc[order]]
    duplicate_ids = ranked.index[ranked.duplicated(keep="first")]
    keeper = ranked.assign(id=out["id"]).groupby(list(key))["id"].transform("first")
    removed = pd.DataFrame({
        "id": out.loc[duplicate_ids, "id"], "model": out.loc[duplicate_ids, "model"],
        "kept_id": keeper.loc[duplicate_ids], "reason": "same model, RAM and storage",
    }).sort_values("id")
    laptops = out.drop(index=duplicate_ids).sort_values("id").reset_index(drop=True)
    report["duplicates_removed"] = len(removed)

    own = raw.loc[out["has_own_review"], ["id", *text_cols]].astype({"id": int})
    reviews = own[own["id"].isin(laptops["id"])].sort_values("id").reset_index(drop=True)

    report["output_rows"] = len(laptops)
    report["families"] = int(laptops["family"].str.casefold().nunique())
    report["output_reviews"] = len(reviews)
    report["coverage"] = {
        c: {"all": round(float(laptops[c].notna().mean()), 4),
            **{s: round(float(g[c].notna().mean()), 4) for s, g in laptops.groupby("source")}}
        for c in laptops.columns if not c.endswith("_status")
    }
    return laptops, reviews, removed, report


def repair_text(raw: pd.DataFrame) -> pd.DataFrame:
    """Undo a wrong decoding in a few source cells ('â€“' is a dash) and drop invisible marks."""
    broken = {"â€“": "–", "â€”": "—", "â€™": "’", "â€œ": "“", "â€\u009d": "”", "â€Ž": "",
              "\u200e": "", "\u200b": ""}
    for column in raw.columns:
        for bad, good in broken.items():
            raw[column] = raw[column].str.replace(bad, good, regex=False)
    return raw


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, default=Path("../data/processed"))
    args = ap.parse_args()

    raw = repair_text(pd.read_csv(args.input, dtype=str))
    laptops, reviews, removed, report = build(raw)
    validate(laptops, reviews)  # raises before anything is written
    digest = hashlib.sha256(args.input.read_bytes()).hexdigest()
    report["input_sha256"] = digest
    args.output_dir.mkdir(parents=True, exist_ok=True)
    laptops.to_parquet(args.output_dir / "laptops.parquet", index=False)
    laptops.to_csv(args.output_dir / "laptops.csv", index=False)
    reviews.to_parquet(args.output_dir / "reviews.parquet", index=False)
    removed.to_csv(args.output_dir / "removed.csv", index=False)
    (args.output_dir / "quality_report.json").write_text(json.dumps(report, indent=2))
    write_database(args.output_dir / "laptopiq.db", laptops, reviews, {
        "input_file": args.input.name, "input_sha256": digest,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "laptops": str(len(laptops)), "reviews": str(len(reviews)),
    })
    print(json.dumps({k: v for k, v in report.items() if k != "coverage"}, indent=2))


if __name__ == "__main__":
    main()
