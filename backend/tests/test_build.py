import pandas as pd
import pytest

from laptopiq.data.build import build

BASE = {
    "brand": "Asus", "cpu_full": "Intel Core i5-1235U", "ram_full": "16 GB, DDR4",
    "battery": "65 W, 3 Cell", "weight_kg": "1.8", "os": "windows", "connectivity": "HDMI: 1",
    "camera": "720p", "extras": None, "summary": None, "pros": None, "cons": None,
    "review": None, "display_brightness_nits": "250.0", "ram_capacity_gb": "16.0",
    "display_size_inches": "15.6", "display_resolution_width": "1920.0",
    "display_resolution_height": "1080.0", "dimension_height_mm": "19.9",
    "dimension_width_mm": "360.0", "dimension_depth_mm": "235.0", "price_usd": "600.0",
    "gpu_full": "NVIDIA GeForce RTX 3050 16 GB", "storage": "SSD: 512 GB",
    "display_full": "15.6 Inches (39.62 cm), 1920 x 1080 Pixels, 141 ppi, FHD, No",
}
TEXT = {"summary": "s", "pros": "p", "cons": "c", "review": "r"}
NBC = {
    "id": "300000", "model": "Asus N", "gpu_full": "Intel Iris Xe Graphics G7",
    "storage": "Samsung , 512 GB , 400 GB free", "battery": "50 Wh Lithium-Ion",
    "camera": "Webcam: HD", "display_full": "14.00 inch 16:9, 1920 x 1080 pixel, IPS",
    "display_size_inches": "14.0", **TEXT,
}


def run(*rows):
    raw = pd.DataFrame([
        {**BASE, "id": str(411111 + i), "model": f"Asus K{i}", **r} for i, r in enumerate(rows)
    ])
    laptops, reviews, removed, report = build(raw.astype(object))
    return laptops.set_index("id"), reviews, removed, report


def test_borrowed_reviews_are_dropped_and_own_reviews_kept():
    laptops, reviews, _, report = run(TEXT, NBC)
    assert not laptops.loc[411111, "has_own_review"]
    assert laptops.loc[300000, "has_own_review"]
    assert reviews["id"].tolist() == [300000]
    assert report["dropped_as_imputed"]["review_text"] == 1


def test_gpu_ram_mixup_is_repaired():
    laptops, *_ = run({"ram_full": "DDR4-2666, 2 Slots", "ram_capacity_gb": "8.0"})
    row = laptops.loc[411111]
    assert row["gpu"] == "NVIDIA GeForce RTX 3050"
    assert row["gpu_type"] == "dedicated"
    assert pd.isna(row["gpu_vram_gb"])
    assert (row["ram_gb"], row["ram_status"]) == (16, "recovered")


def test_conflicting_ram_uses_the_lower_value():
    laptops, *_ = run({"ram_full": "16 GB, DDR4", "gpu_full": "Intel UHD 8 GB"})
    assert laptops.loc[411111, ["ram_gb", "ram_status"]].tolist() == [8, "conflicting"]


@pytest.mark.parametrize(("change", "column"), [
    ({"price_usd": "1625.0000000000002"}, "price_usd"),
    ({"weight_kg": "1.4100000000000001"}, "weight_kg"),
    ({"storage": "64 GB eMMC Flash, 64 GB , 49 GB free"}, "storage_gb"),
    ({"battery": "48 Wh Lithium-Ion"}, "battery_wh"),
    ({"camera": "Webcam: HD"}, "camera"),
    ({}, "brightness_nits"),
    ({"dimension_depth_mm": "17.5"}, "dimension_width_mm"),
])
def test_imputed_or_impossible_values_become_unknown(change, column):
    laptops, *_ = run(change)
    assert pd.isna(laptops.loc[411111, column])


def test_status_is_null_exactly_when_the_value_is():
    laptops, *_ = run({"price_usd": "1625.0000000000002"}, NBC, {})
    for value, status in (("price_usd", "price_status"), ("battery_wh", "battery_status"),
                          ("brightness_nits", "brightness_status"), ("ram_gb", "ram_status")):
        assert (laptops[value].isna() == laptops[status].isna()).all()


def test_duplicates_keep_the_reviewed_listing():
    laptops, _, removed, _ = run({"model": "ASUS n"}, NBC, {"model": "Asus N", "ram_full": "8 GB"})
    assert set(laptops.index) == {300000, 411113}
    assert removed[["id", "kept_id"]].values.tolist() == [[411111, 300000]]


def test_brand_spellings_are_merged():
    laptops, *_ = run({"brand": "realme"}, {"brand": "realme"}, {"brand": "Realme"})
    assert laptops["brand"].unique().tolist() == ["realme"]


def test_contradictions_become_unknown():
    laptops, *_ = run(
        {"cpu_full": "AMD Ryzen 5 7530U", "gpu_full": "Intel Integrated 16 GB"},
        {"weight_kg": "3.0", "display_full": "14 Inches (35.56 cm), 1920 x 1080 Pixels, No"},
    )
    assert laptops.loc[411111, ["gpu", "gpu_type"]].isna().all()
    assert laptops.loc[411112, ["weight_kg", "weight_status"]].isna().all()
