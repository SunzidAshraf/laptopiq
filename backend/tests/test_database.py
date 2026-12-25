import sqlite3

import pytest
from test_build import NBC, run

from laptopiq.data.database import write_database
from laptopiq.data.validate import DataContractError, validate


@pytest.fixture
def data():
    laptops, reviews, _, _ = run({}, NBC, {"price_usd": "1625.0000000000002"})
    return laptops.reset_index(), reviews


def test_valid_data_passes(data):
    validate(*data, floors={})


@pytest.mark.parametrize(("column", "value", "message"), [
    ("price_usd", 5, "price_usd outside"),
    ("gpu_vram_gb", 32, "gpu_vram_gb outside"),
    ("gpu_type", "maybe", "gpu_type has an unexpected value"),
    ("model", " ", "model is missing"),
    ("weight_status", None, "weight_status disagrees"),
    ("os", "macos", "macOS on a non-Apple brand"),
    ("has_own_review", False, "reviews do not match"),
])
def test_contract_catches_bad_rows(data, column, value, message):
    laptops, reviews = data
    laptops = laptops.astype({column: object})
    laptops.loc[laptops["id"] == 300000, column] = value
    with pytest.raises(DataContractError, match=message):
        validate(laptops, reviews, floors={})


def test_contract_catches_lost_coverage(data):
    with pytest.raises(DataContractError, match="price_usd coverage 66.7% is below 98%"):
        validate(*data, floors={"price_usd": 0.98})


def test_database_round_trip_and_keyword_search(data, tmp_path):
    path = tmp_path / "x.db"
    write_database(path, *data, {"laptops": "3"})
    con = sqlite3.connect(path)
    assert con.execute("SELECT count(*) FROM laptops").fetchone() == (3,)
    assert con.execute("SELECT count(*) FROM laptops WHERE price_usd IS NULL").fetchone() == (1,)
    assert con.execute("SELECT typeof(has_own_review) FROM laptops").fetchone() == ("integer",)
    hits = con.execute(
        "SELECT count(*) FROM laptops_fts WHERE laptops_fts MATCH '\"RTX 3050\"'"
    ).fetchone()
    con.close()
    assert hits == (2,)


def test_failed_build_keeps_the_old_database(data, tmp_path):
    laptops, reviews = data
    path = tmp_path / "x.db"
    write_database(path, laptops, reviews, {})
    before = path.read_bytes()
    with pytest.raises(sqlite3.IntegrityError):
        write_database(path, laptops.assign(price_usd=-1.0), reviews, {})
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]
