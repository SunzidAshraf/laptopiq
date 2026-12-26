import sqlite3

import pytest

from laptopiq.chat import Assistant, ChatState
from laptopiq.data.demo import DISLIKED, LIKED, OPPOSITES, both_sides, build, labels
from laptopiq.search.engine import SearchEngine

SECRET = "A wonderfully peculiar sentence from the publisher"


@pytest.fixture
def demo(folder):
    with sqlite3.connect(folder / "laptopiq.db") as con:
        con.execute("UPDATE reviews SET review = ?, summary = ?", [SECRET, SECRET])
        con.execute("INSERT INTO reviews_fts (reviews_fts) VALUES ('rebuild')")
    con.close()
    build(folder / "laptopiq.db", folder / "demo" / "laptopiq.db")
    con = sqlite3.connect(folder / "demo" / "laptopiq.db")
    yield con
    con.close()


@pytest.mark.parametrize("point, side, expected", [
    ("very quiet fans", "pros", ["quiet"]),
    ("long battery life", "pros", ["long battery life"]),
    ("decent battery life", "pros", []),
    ("2 SSD slots", "pros", ["upgradeable memory storage"]),
    ("no keyboard backlight", "cons", ["no keyboard backlight"]),
    ("noticeable backlight bleeding", "cons", []),
    ("slow reaction times of the screen", "cons", []),
    ("heavy throttling on battery", "cons", ["slows down under load"]),
    ("loud under load", "cons", ["loud under load"]),
    ("something nobody has a label for", "cons", []),
    (None, "pros", []),
])
def test_labels(point, side, expected):
    assert labels(point, side) == expected


def test_a_review_that_says_both_keeps_neither():
    assert both_sides("long battery life | bright display", "battery life could be better") == (
        "bright display", "")
    assert set(OPPOSITES) <= set(LIKED) and set(OPPOSITES.values()) <= set(DISLIKED)


def test_only_the_fixed_labels_are_stored(demo):
    rows = demo.execute("SELECT summary, pros, cons, review FROM reviews").fetchall()
    assert rows
    for summary, pros, cons, review in rows:
        assert summary == review == ""
        assert set(filter(None, pros.split(" | "))) <= set(LIKED)
        assert set(filter(None, cons.split(" | "))) <= set(DISLIKED)


def test_no_review_text_is_left_in_the_file(demo, folder):
    raw = (folder / "demo" / "laptopiq.db").read_bytes().lower()
    for text in (SECRET, "peculiar sentence", "great keyboard", "fan is not quiet"):
        assert text.lower().encode() not in raw


def test_the_laptops_are_unchanged(demo, folder):
    with sqlite3.connect(folder / "laptopiq.db") as con:
        rows = con.execute("SELECT * FROM laptops ORDER BY id").fetchall()
    con.close()
    assert demo.execute("SELECT * FROM laptops ORDER BY id").fetchall() == rows


def test_labels_are_not_shown_as_quotes(demo):
    chat = Assistant(demo, SearchEngine(demo), min_mentions=1)
    found = chat.reply("quiet laptop under $1000", ChatState())
    assert found.laptops[0]["labels_only"] and "Its review liked: quiet." in found.text
    about = chat.reply("is the first one noisy?", found.state)
    assert "About noise, its review liked quiet." in about.text
    assert "mentions “" not in found.text and "“" not in about.text


def test_the_full_data_still_quotes_reviews(engine, con):
    found = Assistant(con, engine, min_mentions=1).reply("quiet laptop under $1000", ChatState())
    assert not found.laptops[0]["labels_only"] and "Its review mentions “quiet fan”" in found.text
