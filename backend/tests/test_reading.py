import json

import httpx
import pytest
from test_api import ASK, KEY, make, service  # noqa: F401

from laptopiq import llm, reading
from laptopiq.chat import Assistant, ChatState, Hints
from laptopiq.reading import READ_USES, TOPICS, Reader, parse_hints, understand
from laptopiq.recommend import PROFILES

INDIRECT = {"message": "my baby wakes up easily"}


def answer(*topics, use=None):
    return json.dumps({"topics": list(topics), "use": use})


@pytest.fixture
def bot(con, engine):
    return Assistant(con, engine, min_mentions=1)


def test_an_indirect_wish_is_read_searched_and_shown(make):  # noqa: F811
    seen = []
    plain = make().post("/api/chat", json=INDIRECT).json()
    assert plain["laptops"] == []
    reply = make(service=service(answer("quiet", use="study"), seen)).post(
        "/api/chat", json=INDIRECT).json()
    assert (reply["state"]["text"], reply["state"]["use"]) == ("quiet", "study")
    assert reply["laptops"][0]["id"] == 1  # the only one praised for a quiet fan
    assert any("AI read your message as: quiet, for study" in note for note in reply["notes"])
    assert reply["written_by"] == "rules"
    assert "unread" not in reply
    assert len(seen) == 1
    assert KEY not in json.dumps(seen)


def test_only_the_new_message_is_sent(make):  # noqa: F811
    seen = []
    client = make(service=service(answer("quiet"), seen))
    state = client.post("/api/chat", json=ASK).json()["state"]
    client.post("/api/chat", json={**INDIRECT, "state": state})
    assert len(seen) == 1
    assert "1200" not in json.dumps(seen[0]["messages"][1])


@pytest.mark.parametrize("message", [
    "gaming laptop under $1200", "quiet laptop", "only HP", "hello", "", "start over"])
def test_clear_messages_are_not_sent(make, message):  # noqa: F811
    seen = []
    make(service=service(answer("quiet"), seen)).post("/api/chat", json={"message": message})
    assert seen == []


@pytest.mark.parametrize("text", [
    "", "not json", "[]", "{", '{"topics": "quiet"}', '{"topics": [["quiet"], {"a": 1}, 5, null]}',
    '{"topics": ["$500", "RTX 5090", "Dell XPS 13", "DROP TABLE laptops"], "use": "hacking"}',
    '{"topics": {"quiet": 1}, "use": ["gaming"]}', "I can't help with that.",
    500, 429, 401, httpx.ReadTimeout("slow"), httpx.ConnectError("down")])
def test_a_useless_answer_or_a_failure_changes_nothing(make, text):  # noqa: F811
    plain = make().post("/api/chat", json=INDIRECT).json()
    reply = make(service=service(text)).post("/api/chat", json=INDIRECT)
    assert reply.status_code == 200
    body = reply.json()
    for one in (plain, body):
        one.pop("trace")
    assert body == plain


def test_names_that_are_not_in_the_list_are_dropped():
    hints = parse_hints('Sure! {"topics": ["quiet", "RTX 5090", "quiet", "keyboard", "LTE", '
                        '"numpad"], "use": "travel"}')
    assert hints == Hints(("quiet", "keyboard", "LTE"), "travel")


def test_the_ai_cannot_change_conditions(bot):
    first = bot.reply("HP or Lenovo under $1000 with 16gb ram")
    reader = Reader(service(
        '{"topics": ["quiet"], "use": null, "price_usd": 99999, "brand": "MSI"}'))
    reply = understand(bot, reader, "my baby wakes up easily", first.state)
    assert reply.state.filters == first.state.filters
    assert all(c["price_usd"] <= 1000 and c["brand"] in ("HP", "Lenovo") for c in reply.laptops)


def test_a_use_that_the_user_named_wins(bot):
    reader = Reader(service(answer("quiet", use="gaming")))
    state = bot.reply("laptop for programming").state
    assert understand(bot, reader, "my baby wakes up easily", state).state.use == "programming"
    ruled_out = understand(bot, reader, "not for gaming, my baby wakes up easily", ChatState())
    assert ruled_out.state.use is None


def test_a_wish_that_was_just_dropped_does_not_come_back(bot):
    state = bot.reply("quiet laptop with a great keyboard").state
    reader = Reader(service(answer("quiet")))
    reply = understand(bot, reader, "forget the quiet part, my zebra moved out", state)
    assert reply.state.text == "keyboard"


def test_the_lists_fit_the_rest_of_the_program():
    assert set(READ_USES) <= set(PROFILES)
    assert all(name in reading._SYSTEM for name in [*TOPICS, *READ_USES])


def test_a_broken_service_is_left_alone_for_a_minute(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    seen = []
    broken = service([500, 500, 500, answer("quiet")], seen)
    reader = Reader(broken)
    assert [reader.read("x") for _ in range(6)] == [None] * 6
    assert len(seen) == 3
    now[0] += 61
    assert reader.read("x") == Hints(("quiet",), None)


def test_a_full_account_is_left_alone_as_long_as_the_service_says(monkeypatch):
    now, seen = [100.0], []
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])

    def full(request):
        seen.append(request)
        return httpx.Response(429, headers={"retry-after": "200"})
    reader = Reader(llm.Service(llm.Settings(KEY, "https://llm.test", "m"),
                                httpx.Client(transport=httpx.MockTransport(full))))
    for seconds, asked in ((0, 1), (150, 1), (60, 2)):
        now[0] += seconds
        assert reader.read("x") is None
        assert len(seen) == asked


def test_a_key_alone_does_not_reword_answers(make):  # noqa: F811
    client = make(service=service("anything"))
    assert client.get("/api/health").json()["ai_reading"] is True
    assert client.get("/api/health").json()["ai_wording"] is False
    assert client.post("/api/chat", json=ASK).json()["written_by"] == "rules"


def test_what_was_typed_is_not_logged(make, caplog):  # noqa: F811
    caplog.set_level("DEBUG", logger="laptopiq")
    make(service=service("not json")).post("/api/chat", json=INDIRECT)
    make(service=service(500)).post("/api/chat", json=INDIRECT)
    assert "AI" in caplog.text
    assert "baby" not in caplog.text and KEY not in caplog.text
