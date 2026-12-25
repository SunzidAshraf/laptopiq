import sqlite3

import numpy as np
import pandas as pd
import pytest

from laptopiq.data.database import write_database
from laptopiq.search import vectors as vec
from laptopiq.search.engine import SearchEngine

ROWS = [
    # id, brand, model, price, ram, gpu, gpu_type, weight, refresh, pros, cons
    (1, "Lenovo", "ThinkPad T14", 900, 16, "Intel Iris Xe", "integrated", 1.4, 60,
     "quiet fan | great keyboard", "dim display"),
    (2, "Lenovo", "ThinkPad T14", 950, 32, "Intel Iris Xe", "integrated", 1.4, 60,
     "great keyboard", "loud fan"),
    (3, "Asus", "TUF Gaming A15", 1100, 16, "NVIDIA GeForce RTX 4060", "dedicated", 2.2, 144,
     "fast graphics card", "fan is not quiet"),
    (4, "MSI", "Raider", 2500, 32, "NVIDIA GeForce RTX 4060 Ti", "dedicated", 2.9, 240, None, None),
    (5, "HP", "Pavilion", 500, 8, "Intel UHD", "integrated", 1.7, None, None, None),
    (6, "Acer", "Swift", None, 16, "Intel UHD", "integrated", 1.2, None, None, None),
]


class FakeEmbedder:
    """Three topics, so that 'library' and 'quiet' point the same way."""

    TOPICS = (("quiet", "library", "silent"), ("keyboard", "typing"), ("graphics", "gaming"))

    def question(self, text):
        found = np.array([sum(w in text.lower() for w in topic) for topic in self.TOPICS], float)
        return found / max(np.linalg.norm(found), 1e-9)

    def passages(self, texts):
        return np.array([self.question(t) for t in texts], np.float32)


@pytest.fixture
def folder(tmp_path):
    names = ["id", "brand", "model", "price_usd", "ram_gb", "gpu", "gpu_type", "weight_kg",
             "refresh_hz", "pros", "cons"]
    data = pd.DataFrame(ROWS, columns=names)
    laptops = data.drop(columns=["pros", "cons"]).assign(
        source="kaggle", cpu="x", cpu_name="x", family=data["model"], description=data["model"],
        has_own_review=data["pros"].notna(), screen_inches=14.0, storage_gb=512.0, os="windows",
        cpu_maker="Intel", cpu_family="Core i5", touchscreen=None, panel_type=None,
        intel_generation=12.0, resolution_width=1920, resolution_height=1080, battery_wh=None,
        **dict.fromkeys(("cpu_cores", "gpu_vram_gb", "ssd_gb", "hdd_gb", "brightness_nits",
                         "dimension_width_mm", "dimension_depth_mm", "dimension_height_mm",
                         "connectivity", "camera", "extras", "ram_status", "storage_status")))
    reviews = data[data["pros"].notna()][["id", "pros", "cons"]].assign(summary="", review="r")
    write_database(tmp_path / "laptopiq.db", laptops, reviews, {})
    return tmp_path


@pytest.fixture
def con(folder):
    con = sqlite3.connect(folder / "laptopiq.db", check_same_thread=False)
    yield con
    con.close()


@pytest.fixture
def engine(con, folder):
    return SearchEngine(con, FakeEmbedder(), vec.build(con, folder, "reviews", FakeEmbedder()))
