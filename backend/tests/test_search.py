import pytest
from conftest import FakeEmbedder

from laptopiq.search import vectors as vec
from laptopiq.search.engine import SearchEngine, fuse
from laptopiq.search.filters import Filter, matching


def ids(hits):
    return [hit.id for hit in hits]


def test_every_result_meets_every_filter(engine):
    result = engine.search("quiet laptop under $1000 with 16GB RAM", one_per_family=False)
    assert set(ids(result.hits)) == {1, 2}
    assert result.total == 2


def test_unknown_specs_never_match_but_are_counted(engine):
    result = engine.search("under $3000")
    assert 6 not in ids(result.hits)
    assert (result.total, result.unknown) == (5, 1)


def test_graphics_model_does_not_match_the_ti_version(con):
    assert matching(con, [Filter("gpu", "contains", ("RTX 4060",))]).ids == (3,)
    assert matching(con, [Filter("gpu", "contains", ("RTX 4060 Ti",))]).ids == (4,)


def test_not_quiet_in_the_cons_is_never_praise(engine):
    result = engine.search("quiet", one_per_family=False)
    assert ids(result.hits)[0] == 1
    assert result.hits[0].praise == ("quiet fan",)
    assert "review words" not in {h.id: h for h in result.hits}[3].found_by


def test_meaning_finds_other_words(engine):
    result = engine.search("no sound in the library")
    assert ids(result.hits)[0] == 1
    assert "review meaning" in result.hits[0].found_by


def test_search_works_without_meaning(con):
    result = SearchEngine(con).search("quiet typing machine")
    assert ids(result.hits) == [1]
    assert result.trace["meaning_search"] == "off"


def test_one_result_per_product_line(engine):
    result = engine.search("keyboard")
    assert sum(hit.family == "ThinkPad T14" for hit in result.hits) == 1
    assert result.hits[0].similar_models == 1


def test_filters_alone_are_sorted_by_price(engine):
    result = engine.search("Lenovo or HP", one_per_family=False)
    assert ids(result.hits) == [5, 1, 2]
    assert result.ordered_by == "price, lowest first"


def test_wishes_move_laptops_but_remove_none(engine):
    result = engine.search("lightweight keyboard", one_per_family=False)
    assert "preferences" in result.hits[0].found_by
    assert 3 in ids(result.hits)  # 2.2 kg, still listed
    assert 6 not in ids(result.hits)  # light, but nothing links it to "keyboard"


def test_nothing_found_shows_the_nearest_and_why(engine):
    result = engine.search("RTX 4060 under $1000")
    assert (result.hits, result.total) == ([], 0)
    assert ids(result.nearest) == [3]
    assert result.nearest[0].misses.field == "price_usd"
    assert {r.dropped.field: r.count for r in result.relaxations} == {"gpu": 3, "price_usd": 1}


def test_contradiction_gives_no_nearest_options(engine):
    result = engine.search("over $2000 but under $1000")
    assert (result.hits, result.nearest, result.unknown) == ([], [], 0)


def test_off_topic_request_is_called_a_loose_match(engine):
    result = engine.search("sourdough bread")
    assert any("loose matches" in note for note in result.notes)


@pytest.mark.parametrize("text", ["", "   ", "???", "laptop"])
def test_empty_request_asks_for_more(engine, text):
    result = engine.search(text)
    assert not result.hits
    assert "Describe the laptop" in result.notes[0]


@pytest.mark.parametrize("text", [
    'quiet" OR 1=1 --', "NEAR(quiet keyboard)", "quiet* AND -keyboard", "'; DROP TABLE laptops; --",
    "pros:quiet", "café ünïcode 笔记本",
])
def test_strange_input_is_harmless(engine, con, text):
    engine.search(text)
    assert con.execute("SELECT count(*) FROM laptops").fetchone() == (6,)


def test_rank_fusion_rewards_agreement():
    places = fuse([("a", [1, 2]), ("b", [3, 2])])
    assert places == {1: {"a": 1}, 2: {"a": 2, "b": 2}, 3: {"b": 1}}


def test_vectors_of_changed_data_are_not_used(con, folder):
    vec.build(con, folder, "reviews", FakeEmbedder())
    assert vec.load(con, folder, "reviews") is not None
    con.execute("UPDATE reviews SET pros = 'something else' WHERE id = 1")
    assert vec.load(con, folder, "reviews") is None
