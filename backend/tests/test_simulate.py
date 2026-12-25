import pytest

from laptopiq import chat
from laptopiq.chat import Assistant
from laptopiq.search.query import parse
from laptopiq.simulate import simulate


def test_random_conversations_have_no_faults(con, engine):
    report = simulate(Assistant(con, engine, min_mentions=1), con, 150, seed=3)
    assert dict(report.problems) == {}
    assert report.laptops > 200


@pytest.mark.parametrize("field, problem", [
    ("price_usd", "breaks a condition: price"), ("brand", "breaks a condition: brand"),
    ("ram_gb", "breaks a condition: ram")])
def test_the_checker_notices_a_condition_that_is_ignored(con, engine, monkeypatch, field, problem):
    def forgetful(text):
        query = parse(text)
        query.filters = [f for f in query.filters if f.field != field]
        return query
    monkeypatch.setattr(chat, "parse", forgetful)
    report = simulate(Assistant(con, engine, min_mentions=1), con, 150, seed=3)
    assert problem in report.problems
