import pytest

from laptopiq.recommend import PARTS, PROFILES, Recommender
from laptopiq.tiers import at_least_as_fast, cpu_score, gpu_score


def test_weights_of_every_use_add_up_to_one():
    for profile in PROFILES.values():
        assert sum(profile.weights.values()) == pytest.approx(1)
        assert set(profile.weights) <= set(PARTS)


@pytest.mark.parametrize(("slower", "faster"), [
    ("NVIDIA GeForce RTX 4060", "NVIDIA GeForce RTX 4070 Laptop GPU"),
    ("NVIDIA GeForce RTX 3050", "NVIDIA GeForce RTX 3050 Ti Laptop GPU"),
    ("Intel UHD 620", "NVIDIA GeForce MX350"),
    ("Intel UHD 620", "Intel Iris Xe"),
    ("AMD Radeon 780M", "NVIDIA GeForce GTX 1650"),
    ("NVIDIA RTX 2000 Ada", "NVIDIA RTX 5000 Ada Generation Laptop"),
])
def test_order_of_graphics_cards(slower, faster):
    assert gpu_score(slower, None) < gpu_score(faster, None)


def test_workstation_cards_are_not_read_as_gaming_cards():
    assert gpu_score("NVIDIA RTX 2000 Ada", "dedicated") != gpu_score("RTX 2050", "dedicated")
    assert gpu_score(None, None) is None


@pytest.mark.parametrize(("slower", "faster"), [
    (("Intel Core i5-8250U", "Core i5", 8), ("Intel Core i5-1235U", "Core i5", 12)),
    (("Intel Core i5-12450H", "Core i5", 12), ("Intel Core i7-12700H", "Core i7", 12)),
    (("AMD Ryzen 5 3500U", "Ryzen 5", None), ("AMD Ryzen 5 7640HS", "Ryzen 5", None)),
    (("AMD Ryzen 5 7520U", "Ryzen 5", None), ("AMD Ryzen 5 7530U", "Ryzen 5", None)),
    (("Intel Celeron N4020", "Celeron", None), ("Intel Core i3-1115G4", "Core i3", 11)),
    (("Apple M1", "M1", None), ("Apple M4", "M4", None)),
])
def test_order_of_processors(slower, faster):
    assert cpu_score(*slower) < cpu_score(*faster)


def test_or_better_includes_the_card_itself():
    found = at_least_as_fast("RTX 4060")
    assert {"RTX 4060", "RTX 4070", "RTX 3080"} <= set(found)
    assert not {"RTX 4050", "RTX 3060", "MX450"} & set(found)


def test_ranking_follows_the_use(con):
    everyone = [r[0] for r in con.execute("SELECT id FROM laptops")]
    recommender = Recommender(con)
    assert recommender.ranking("gaming", everyone, ignore_price=True)[0] == 4  # RTX 4060 Ti
    assert recommender.ranking("travel", everyone)[-1] == 4  # 2.9 kg and $2,500
    assert set(recommender.ranking("gaming", [1, 5])) == {1, 5}
    assert recommender.ranking("gaming", []) == []


def test_unknown_specs_are_shown_as_unknown_and_earn_nothing(con):
    fit = Recommender(con).fit(6, "everyday")  # no price
    assert fit.parts["low price"] is None
    assert fit.score <= 100 - fit.weights["low price"]


def test_suspicious_prices_earn_nothing(con):
    assert Recommender(con, distrust_price=[5]).fit(5, "everyday").parts["low price"] is None
    assert Recommender(con).fit(5, "everyday").parts["low price"] > 0
