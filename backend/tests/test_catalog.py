import pytest
from fastapi.testclient import TestClient

from laptopiq.api import create_app
from laptopiq.llm import Service, Settings
from laptopiq.scope import from_listing


@pytest.fixture
def client(engine, tmp_path):
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<p>the page</p>")
    with TestClient(create_app(engine, Service(Settings()), page=page)) as client:
        yield client


def ids(client, query=""):
    answer = client.get(f"/api/laptops{query}")
    assert answer.status_code == 200, answer.text
    return [laptop["id"] for laptop in answer.json()["laptops"]]


def test_without_filters_every_laptop_is_listed_once(client):
    answer = client.get("/api/laptops").json()
    assert sorted(x["id"] for x in answer["laptops"]) == [1, 2, 3, 4, 5, 6]
    assert (answer["total"], answer["page"], answer["pages"], answer["unknown"]) == (6, 1, 1, 0)


@pytest.mark.parametrize(("query", "expected"), [
    ("?brand=HP", {5}), ("?brand=HP&brand=MSI", {4, 5}), ("?graphics=dedicated", {3, 4}),
    ("?price_max=950", {1, 2, 5}), ("?price_min=950&price_max=1100", {2, 3}),
    ("?price_max=122000&currency=bdt", {1, 2, 5}), ("?ram_min=32", {2, 4}),
    ("?weight_max=1.4", {1, 2, 6}), ("?reviewed=true", {1, 2, 3}), ("?q=rtx 4060", {3, 4}),
    ("?q=THINKPAD t14", {1, 2}), ("?q=raider iris", set()), ("?q=%25", set()), ("?q=_", set()),
    ("?q=thinkpad&ram_min=32&reviewed=true", {2}), ("?screen_min=15", set()),
    ("?storage_min=512", {1, 2, 3, 4, 5, 6}), ("?storage_min=1024", set())])
def test_filters(client, query, expected):
    assert set(ids(client, query)) == expected


def test_a_laptop_with_an_unknown_spec_is_left_out_and_counted(client):
    answer = client.get("/api/laptops?price_max=100000&q=swift").json()
    assert (answer["total"], answer["unknown"]) == (0, 1)
    assert client.get("/api/laptops?price_max=100000&q=raider").json()["unknown"] == 0
    assert client.get("/api/laptops?price_max=100000").json()["unknown"] == 1


@pytest.mark.parametrize(("sort", "expected"), [
    ("price", [5, 1, 2, 3, 4, 6]), ("price_desc", [4, 3, 2, 1, 5, 6]),  # unknown price is last
    ("weight", [6, 1, 2, 5, 3, 4]), ("ram", [2, 4, 1, 3, 6, 5]),
    ("name", [5, 4, 6, 1, 2, 3])])
def test_order(client, sort, expected):
    assert ids(client, f"?sort={sort}") == expected


@pytest.mark.parametrize("use", ["general", "gaming", "travel"])
def test_the_score_order_follows_the_shown_score(client, use):
    shown = client.get(f"/api/laptops?use={use}").json()["laptops"]
    scores = [x["fit"]["score"] for x in shown]
    assert scores == sorted(scores, reverse=True)


def test_pages_hold_every_laptop_exactly_once(client, monkeypatch):
    monkeypatch.setattr("laptopiq.catalog.PAGE_SIZE", 4)
    first, second = ids(client, "?sort=price"), ids(client, "?sort=price&page=2")
    assert (len(first), len(second)) == (4, 2)
    assert sorted(first + second) == [1, 2, 3, 4, 5, 6]
    assert client.get("/api/laptops?page=99").json()["page"] == 2


@pytest.mark.parametrize("query", [
    "?sort=drop", "?nope=1", "?price_max=nan", "?price_max=-1", "?page=0", "?ram_min=lots",
    "?graphics=best", "?use=cooking", "?q=" + "a" * 101])
def test_wrong_addresses_are_refused(client, query):
    assert client.get(f"/api/laptops{query}").status_code == 422


def test_values_never_become_sql(client):
    assert ids(client, "?brand=HP' OR '1'='1") == []
    assert ids(client, "?q=' OR 1=1 --") == []


def test_facets_count_the_laptops(client):
    facets = client.get("/api/facets").json()
    assert facets["brand"][0] == {"value": "Lenovo", "count": 2}
    assert (facets["total"], facets["reviewed"]) == (6, 3)
    assert "gaming" in facets["uses"]


def test_details_show_every_score_and_related_laptops(client):
    found = client.get("/api/laptops/1?use=programming&currency=bdt").json()
    laptop = found["laptop"]
    assert laptop["price"] == "$900 (about ৳109,800)"
    assert laptop["pros"] == ["quiet fan", "great keyboard"]
    assert {s["use"] for s in laptop["scores"]} >= {"general", "gaming", "programming"}
    assert [x["id"] for x in found["variants"]] == [2]
    assert found["variant_count"] == 1
    others = {x["id"] for x in found["alternatives"]}
    assert others == {5, 6}  # same kind of graphics, another product line


def test_unknown_specs_stay_unknown(client):
    laptop = client.get("/api/laptops/6").json()["laptop"]
    assert laptop["price_usd"] is None and laptop["price"] == ""
    assert laptop["battery_wh"] is None and laptop["connectivity"] is None


@pytest.mark.parametrize(("laptop", "status"), [("999", 404), ("abc", 422), ("-1", 422),
                                                ("9" * 30, 422)])
def test_a_laptop_that_does_not_exist(client, laptop, status):
    assert client.get(f"/api/laptops/{laptop}").status_code == status


def test_page_addresses_can_be_reloaded(client):
    for address in ("/", "/laptops", "/laptops/1"):
        assert "the page" in client.get(address).text
    assert client.get("/api/nothing").status_code == 404


def test_browsing_has_its_own_limit(engine, tmp_path):
    with TestClient(create_app(engine, Service(Settings()), 1, tmp_path / "none")) as client:
        assert [client.get("/api/facets").status_code for _ in range(5)] == [200] * 4 + [429]
        assert client.post("/api/chat", json={"message": "hello"}).status_code == 200


def test_the_listing_answers_about_ports():
    listed = {"connectivity": "HDMI: 1, VGA: No", "camera": "720p", "extras": ""}
    assert "HDMI: 1, VGA: No" in from_listing("does it have hdmi", listed)
    assert "720p" in from_listing("how is the webcam", listed)
    assert from_listing("is the keyboard backlit", listed) == ""
    assert from_listing("is it portable and supported", listed) == ""
    assert len(from_listing("ports", {"connectivity": "USB, " * 200})) < 400
