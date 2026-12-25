import pytest

from laptopiq.language import bangla, spelling


def test_bangla_script_becomes_known_words():
    assert bangla("গেমিং ল্যাপটপ ৫০ হাজার টাকা") == "gaming laptop 50 hajar taka"
    assert bangla("plain English") == "plain English"


def test_spelling_is_corrected_and_said():
    text, notes = spelling("gaming labtop undr 1000 lenvo", set())
    assert text == "gaming laptop under 1000 lenovo"
    assert "I read “labtop” as “laptop”." in notes
    assert len(notes) == 3


@pytest.mark.parametrize("word", ["laptops", "Asus", "programmer", "gamer", "student", "14", "tab"])
def test_correct_words_stay(word):
    assert spelling(word, set()) == (word, [])


def test_words_from_reviews_and_product_names_stay():
    assert spelling("penbook", {"penbook"}) == ("penbook", [])
    assert spelling("penbook", set())[0] == "zenbook"
