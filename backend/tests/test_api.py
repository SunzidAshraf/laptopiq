import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from laptopiq.api import create_app, read_env
from laptopiq.llm import Service, Settings

ASK = {"message": "gaming laptop under $1200"}
KEY = "test-key-not-real"


def service(answer, seen=None, reword=False):
    """A simulated AI service. The answer is a text, an error status, an exception, or a list."""
    answers = iter(answer) if isinstance(answer, list) else None

    def handle(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        now = next(answers) if answers else answer
        if isinstance(now, Exception):
            raise now
        if isinstance(now, int):
            return httpx.Response(now)
        return httpx.Response(200, json={"choices": [{"message": {"content": now}}]})
    return Service(Settings(KEY, "https://llm.test", "m", reword=reword),
                   httpx.Client(transport=httpx.MockTransport(handle)))


@pytest.fixture
def make(engine, tmp_path):
    clients = []

    def build(**options):
        options.setdefault("service", Service(Settings()))
        client = TestClient(create_app(engine, page=tmp_path / "none", **options))
        client.__enter__()
        clients.append(client)
        return client
    yield build
    for client in clients:
        client.__exit__(None, None, None)


def test_a_conversation_over_the_api(make):
    client = make()
    first = client.post("/api/chat", json=ASK).json()
    assert first["laptops"][0]["id"] == 3
    second = client.post("/api/chat", json={"message": "cheaper", "state": first["state"]})
    assert second.status_code == 200
    assert second.json()["state"]["filters"][0]["value"] == 880
    assert second.headers["x-content-type-options"] == "nosniff"
    assert len(second.headers["x-trace-id"]) == 12


def test_health(make):
    assert make().get("/api/health").json() == {
        "status": "ok", "laptops": 6, "meaning_search": True, "ai_reading": False,
        "ai_wording": False}


@pytest.mark.parametrize("body", [
    {"message": "x" * 501},
    {"message": 5},
    {"message": "hi", "extra": 1},
    {"state": {"filters": [{"field": "price_usd; DROP TABLE laptops", "op": "<=", "value": 1}]}},
    {"state": {"filters": [{"field": "price_usd", "op": "OR 1=1 --", "value": 1}]}},
    {"state": {"filters": [{"field": "brand", "op": "in", "value": 5}]}},
    {"state": {"filters": [{"field": "price_usd", "op": "<=", "value": ["a"]}]}},
    {"state": {"preferences": [{"name": "x", "field": "id) --", "op": "<=", "value": 1}]}},
    {"state": {"use": "hacking"}},
    {"message": "why the first one?", "state": {"shown": [10**30]}},
    {"message": "why the first one?", "state": {"shown": [12345]}},
    {"state": {"filters": [{"field": "ram_gb", "op": ">=", "value": 8}] * 21}},
])
def test_bad_input_is_refused_and_not_a_crash(make, body):
    client = make()
    assert client.post("/api/chat", json=body).status_code == 422
    assert client.get("/api/health").json()["laptops"] == 6


def test_large_bodies_and_floods_are_refused(make):
    client = make(per_minute=3)
    assert client.post("/api/chat", content=b"x" * 30_000).status_code == 413
    codes = [client.post("/api/chat", json=ASK).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_good_ai_wording_is_used_and_only_the_text_changes(make):
    text = "The **TUF Gaming A15** at $1,100 suits you: it has RTX 4060 graphics."
    seen = []
    plain = make().post("/api/chat", json=ASK).json()
    worded = make(service=service(text, seen, reword=True)).post("/api/chat", json=ASK).json()
    assert (worded["text"], worded["written_by"]) == (text, "ai")
    assert worded["laptops"] == plain["laptops"]
    assert KEY not in json.dumps(seen)


@pytest.mark.parametrize("answer", [
    "The **TUF Gaming A15** costs only $899 and has RTX 4060 graphics.",  # invented price
    "Get the **ROG Strix G16** instead of the **TUF Gaming A15**, it is better.",  # not in the list
    "I would simply buy any gaming laptop you can find in a shop near you.",  # drops the pick
    "The **TUF Gaming A15** is great, see https://shop.example for more.",
    "", 500, 429, httpx.ReadTimeout("slow"),
])
def test_wrong_or_failed_ai_wording_falls_back(make, answer):
    plain = make().post("/api/chat", json=ASK).json()
    reply = make(service=service(answer, reword=True)).post("/api/chat", json=ASK).json()
    assert (reply["text"], reply["written_by"]) == (plain["text"], "rules")


def test_the_key_is_never_printed():
    assert KEY not in repr(Settings(KEY))


def test_many_users_at_once_get_their_own_answers(make):
    client = make(per_minute=10_000)
    questions = ["gaming laptop under $1200", "quiet laptop", "only Lenovo", "RTX 4060 under $1000",
                 "cheapest HP", "light laptop for study"] * 40

    def ask(question):
        response = client.post("/api/chat", json={"message": question})
        body = response.json()
        body.pop("trace", None)
        return response.status_code, body

    alone = {question: ask(question) for question in set(questions)}
    with ThreadPoolExecutor(12) as pool:
        together = list(pool.map(ask, questions))
    assert all(answer == alone[q] for q, answer in zip(questions, together, strict=True))


def test_settings_file(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "already-set")
    monkeypatch.setenv("LLM_API_KEY", "x")
    monkeypatch.delenv("LLM_API_KEY")
    (tmp_path / ".env").write_text(f'# note=1\nLLM_API_KEY="{KEY}"\nLLM_MODEL=other\n\nbroken line')
    read_env(tmp_path / ".env")
    settings = Settings.from_env()
    assert (settings.key, settings.model) == (KEY, "already-set")
    assert not settings.reword and not Settings().reword
    monkeypatch.setenv("LLM_REWORD", "yes")
    assert Settings.from_env().reword
    read_env(tmp_path / "missing")
