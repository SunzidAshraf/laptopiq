import pytest

from laptopiq.search.filters import Filter
from laptopiq.search.query import parse


def conditions(text):
    return {(f.field, f.op, f.value) for f in parse(text).filters}


@pytest.mark.parametrize(("text", "expected"), [
    ("under $1200", {("price_usd", "<=", 1200)}),
    ("below 1,200 dollars", {("price_usd", "<=", 1200)}),
    ("$1.5k max", {("price_usd", "<=", 1500)}),
    ("for travel, 1.5k max", {("price_usd", "<=", 1500)}),
    ("max 900", {("price_usd", "<=", 900)}),
    ("budget 700", {("price_usd", "<=", 700)}),
    ("more than $500", {("price_usd", ">=", 500)}),
    ("between 800 and 1200 dollars", {("price_usd", ">=", 800), ("price_usd", "<=", 1200)}),
    ("$800-$1200", {("price_usd", ">=", 800), ("price_usd", "<=", 1200)}),
    ("around $1000", {("price_usd", ">=", 850), ("price_usd", "<=", 1150)}),
    ("16GB RAM", {("ram_gb", ">=", 16)}),
    ("at least 16 GB of memory", {("ram_gb", ">=", 16)}),
    ("exactly 8GB RAM", {("ram_gb", "=", 8)}),
    ("ram 32gb", {("ram_gb", ">=", 32)}),
    ("16gb ddr5 ram 8gb vram", {("ram_gb", ">=", 16), ("gpu_vram_gb", ">=", 8)}),
    ("1TB SSD", {("storage_gb", ">=", 1000)}),
    ("16gb, 512gb", {("ram_gb", ">=", 16), ("storage_gb", ">=", 512)}),
    ("14 inch", {("screen_inches", ">=", 13.7), ("screen_inches", "<=", 14.7)}),
    ('15.6"', {("screen_inches", ">=", 15.5), ("screen_inches", "<=", 15.7)}),
    ("smaller than 14 inches", {("screen_inches", "<=", 14)}),
    ("lighter than 1.5 kg", {("weight_kg", "<=", 1.5)}),
    ("under 3 lbs", {("weight_kg", "<=", 1.36)}),
    ("144hz display", {("refresh_hz", ">=", 144)}),
    ("4k screen", {("resolution_height", ">=", 2160)}),
    ("RTX 4060", {("gpu", "contains", ("RTX 4060",))}),
    ("rtx3050ti", {("gpu", "contains", ("RTX 3050 Ti",))}),
    ("4060 laptop for 1000", {("gpu", "contains", ("RTX 4060",)), ("price_usd", "<=", 1000)}),
    ("no dedicated gpu", {("gpu_type", "in", ("integrated",))}),
    ("HP or Dell", {("brand", "in", ("HP", "Dell"))}),
    ("no hp or asus", {("brand", "not in", ("HP", "Asus"))}),
    ("i5 or ryzen 5", {("cpu_family", "in", ("Core i5", "Ryzen 5"))}),
    ("i7 or better", {("cpu_family", "in", ("Core i7", "Core i9"))}),
    ("intel core ultra 7", {("cpu_family", "in", ("Core Ultra 7",))}),
    ("not a Chromebook", {("os", "not in", ("chromeos",))}),
    ("without touchscreen", {("touchscreen", "=", 0)}),
    ("oled display", {("panel_type", "in", ("OLED",))}),
    ("macbook air m3", {("model", "contains", ("macbook air",)), ("cpu_family", "in", ("M3",))}),
])
def test_filters_are_read(text, expected):
    assert conditions(text) == expected


@pytest.mark.parametrize(("text", "usd"), [
    ("budget 1 lakh taka", 820), ("1,20,000 tk", 984), ("under 80000", 656),
    ("max 60000 bdt", 492), ("৳122000", 1000),
])
def test_taka_is_converted_and_said(text, usd):
    parsed = parse(text)
    assert [(f.field, f.op, f.value) for f in parsed.filters] == [("price_usd", "<=", usd)]
    assert "assumed 122 taka per dollar" in parsed.notes[0]


@pytest.mark.parametrize("text", [
    "laptop with 2 fans and 3 usb ports", "at least 10 hours of battery life",
    "does not make noise in the library", "", "???", "cool surface temperatures",
])
def test_other_numbers_and_words_are_not_turned_into_filters(text):
    assert not parse(text).filters


def test_what_is_left_becomes_the_search_text():
    parsed = parse("Gaming laptop under $1200 with 16GB RAM and quiet fans")
    assert parsed.text == "quiet Gaming"
    assert parsed.concepts == ["quiet"]
    assert [f.source for f in parsed.filters] == ["16GB RAM", "under $1200"]


def test_vague_words_are_wishes_and_not_filters():
    parsed = parse("cheap lightweight laptop")
    assert not parsed.filters
    assert [p.name for p in parsed.preferences] == ["light", "affordable"]


def test_comparison_with_another_laptop_is_not_a_filter():
    parsed = parse("macbook alternative with long battery life")
    assert not parsed.filters
    assert "not built yet" in parsed.notes[0]


def test_contradiction_is_reported():
    parsed = parse("over $2000 but under $1000")
    assert parsed.contradictory
    assert "contradict" in parsed.notes[-1]


@pytest.mark.parametrize(("name", "op", "value"), [
    ("price_usd; DROP TABLE laptops", "<=", 1), ("price_usd", "OR 1=1 --", 1),
    ("description", "contains", ("x",)), ("brand", "in", ()), ("brand", "in", (5,)),
    ("price_usd", "<=", ("a",)), ("price_usd", "<=", "900"),
])
def test_only_listed_columns_and_operators_can_reach_sql(name, op, value):
    with pytest.raises(ValueError):
        Filter(name, op, value)


@pytest.mark.parametrize("text", [
    "anything but HP", "I don't like HP", "everything except HP", "not from HP", "I hate hp",
    "never HP", "don't show me HP"])
def test_brands_can_be_ruled_out(text):
    found = parse(text)
    assert [(f.field, f.op, f.value) for f in found.filters] == [("brand", "not in", ("HP",))]


@pytest.mark.parametrize("text, expected", [
    ("16 gb, 512 ssd", {("ram_gb", ">=", 16.0), ("storage_gb", ">=", 512.0)}),
    ("14 inches and up to $400", {("price_usd", "<=", 400.0), ("screen_inches", ">=", 13.7),
                                  ("screen_inches", "<=", 14.7)}),
    ("windows 11 and 15 inch", {("os", "in", ("windows",)), ("screen_inches", ">=", 14.7),
                                ("screen_inches", "<=", 15.7)}),
    ("$1000 or more", {("price_usd", ">=", 1000.0)}),
    ("500 dollars at least", {("price_usd", ">=", 500.0)}),
    ("4g sim slot", set()),
    ("500 theke 700 dollar", {("price_usd", ">=", 500.0), ("price_usd", "<=", 700.0)}),
    ("no nvidia", {("gpu", "not contains", ("NVIDIA",))}),
    ("rtx laptop", {("gpu", "contains", ("RTX",))}),
    ("rtx 4060 laptop", {("gpu", "contains", ("RTX 4060",))}),
    ("ram 16 ssd 1tb", {("ram_gb", ">=", 16.0), ("storage_gb", ">=", 1000.0)}),
    ("14in", {("screen_inches", ">=", 13.7), ("screen_inches", "<=", 14.7)}),
    ("16/512", {("ram_gb", ">=", 16.0), ("storage_gb", ">=", 512.0)}),
    ("8GB/1TB", {("ram_gb", ">=", 8.0), ("storage_gb", ">=", 1000)}),
    ("6gb graphics card", {("gpu_vram_gb", ">=", 6.0)}),
    ("i7 12th gen", {("cpu_family", "in", ("Core i7",)), ("intel_generation", "=", 12.0)}),
    ("12th gen or newer", {("intel_generation", ">=", 12.0)}),
    ("my budget is 1200 but can stretch to 1400", {("price_usd", "<=", 1400.0)}),
    ("$2000 max 16 inch", {("price_usd", "<=", 2000.0), ("screen_inches", ">=", 15.7),
                           ("screen_inches", "<=", 16.7)}),
    ("around $1000, max 1.3 kg", {("price_usd", ">=", 850.0), ("price_usd", "<=", 1150.0),
                                  ("weight_kg", "<=", 1.3)}),
    ("asus tuf vs hp victus", {("model", "contains", ("tuf", "victus"))}),
    ("dell xps vs macbook pro", {("model", "contains", ("xps", "macbook pro"))}),
    ("nothing above 1000", {("price_usd", "<=", 1000.0)}),
    ("not over $900", {("price_usd", "<=", 900.0)}),
    ("don't go above 1200", {("price_usd", "<=", 1200.0)}),
    ("nothing under 500 dollars", {("price_usd", ">=", 500.0)}),
    ("between 80k and 1 lakh", {("price_usd", ">=", 656), ("price_usd", "<=", 820)}),
    ("13 inches or less", {("screen_inches", "<=", 13.7)}),
    ("1.5 kg or less", {("weight_kg", "<=", 1.5)}),
    ("rtx 4060 or rtx 4070", {("gpu", "contains", ("RTX 4060", "RTX 4070"))}),
])
def test_everyday_ways_to_name_specs(text, expected):
    found = {(f.field, f.op, f.value) for f in parse(text).filters}
    assert found == expected


@pytest.mark.parametrize("text, usd", [
    ("80k er moddhe", 656), ("60000 tak", 492), ("1lac 20 hajar", 984), ("budget 70k", 574)])
def test_local_ways_to_name_a_budget(text, usd):
    assert [(f.op, f.value) for f in parse(text).filters] == [("<=", usd)]


def test_two_in_one_is_a_touchscreen_with_a_warning():
    found = parse("2 in 1 touchscreen laptop")
    assert [f.field for f in found.filters] == ["touchscreen"]
    assert any("folds" in note for note in found.notes)


@pytest.mark.parametrize("text, words", [
    ("no noise in the library", "quiet"),
    ("lasts a whole day without a charger", "long battery life"),
    ("must survive load shedding", "long battery life"), ("for zoom meetings", "good webcam"),
    ("does not get hot", "cool surface temperatures"), ("I use it outdoors", "bright display"),
])
def test_everyday_phrases_become_reviewers_words(text, words):
    assert words in parse(text).concepts


@pytest.mark.parametrize("text", ["lenovo yoga slim 7", "gaming laptop under $900", "i7 16gb"])
def test_names_and_specs_are_not_everyday_phrases(text):
    assert parse(text).concepts == []
