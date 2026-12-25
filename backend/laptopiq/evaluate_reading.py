"""Does the AI step help? The whole chatbot, with and without it. Needs a key in .env.

    python -m laptopiq.evaluate_reading

Sends about 60 test messages to the AI service, slowly enough for a free account (about 7 minutes).
With --replay it uses the answers saved in evaluation/ai_answers.json, and needs no key.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from pathlib import Path

from laptopiq.api import DATA, ROOT, read_env
from laptopiq.chat import Assistant, ChatState, Hints
from laptopiq.llm import Service, Settings
from laptopiq.reading import Reader, understand
from laptopiq.search.engine import SearchEngine
from laptopiq.search.evaluate import TOP, ranked
from laptopiq.search.query import ParsedQuery


class Recorded(Reader):
    """Saves every answer, so the scores can be repeated without asking the service again."""

    def __init__(self, service: Service, path: Path, wait: float, replay: bool) -> None:
        super().__init__(service)
        self.path, self.wait, self.replay = path, wait, replay
        self.saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        self.ms: list[float] = []
        self.missing = 0
        self._last = 0.0

    @property
    def on(self) -> bool:
        return True

    def read(self, message: str) -> Hints | None:
        if not self.replay:
            hints = None
            for _ in range(3):
                time.sleep(max(0.0, self._last + self.wait - time.monotonic()))
                self._last = time.monotonic()
                hints = super().read(message)
                if hints is not None:
                    self.ms.append(1000 * (time.monotonic() - self._last))
                    break
            self.saved.pop(message, None)
            if hints is not None:
                self.saved[message] = {"topics": hints.topics, "use": hints.use}
            self.path.write_text(json.dumps(self.saved, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8", newline="\n")
        found = self.saved.get(message)
        self.missing += found is None
        return Hints(tuple(found["topics"]), found["use"]) if found else None


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--wait", type=float, default=7.0, help="seconds between AI calls")
    parser.add_argument("--replay", action="store_true", help="use the saved answers")
    parser.add_argument("--sets", nargs="+", default=["opinions_unseen", "opinions_ai"])
    options = parser.parse_args()
    read_env(ROOT / ".env")
    settings = Settings.from_env()
    if not settings.key and not options.replay:
        parser.error("No LLM_API_KEY in .env, so there is nothing to measure.")
    data = json.loads((ROOT / "evaluation" / "search_queries.json").read_text(encoding="utf-8"))
    engine = SearchEngine.open(DATA)
    bot = Assistant(engine.con, engine)
    reader = Recorded(Service(settings), ROOT / "evaluation" / "ai_answers.json", options.wait,
                      options.replay)
    off = Reader(Service(Settings()))
    reviews = engine.con.execute(
        "SELECT id, coalesce(pros,''), coalesce(cons,'') FROM reviews").fetchall()
    everything = {r[0] for r in engine.con.execute("SELECT id FROM laptops")}

    def right(text: str, item: dict[str, str]) -> float:
        if not text:  # no wish was read, so the chatbot shows nothing useful
            return 0.0
        good = {i for i, p, c in reviews if re.search(item["pros"], p, re.I)
                and not re.search(item["cons"], c, re.I)}
        found = ranked(engine, ParsedQuery(text, text=text), everything,
                       ("review words", "review meaning", "spec words"))
        return sum(i in good for i in found) / TOP

    print(f"Model: {settings.model}")
    for name in options.sets:
        before, after = [], []
        print(f"\n{name}: right laptops in the top {TOP}, rules only / with AI")
        for item in data[name]:
            message = item["reworded"]
            plain = understand(bot, off, message, ChatState()).state.text
            read = understand(bot, reader, message, ChatState()).state.text
            before.append(right(plain, item))
            after.append(right(read, item))
            print(f"  {before[-1]:.1f} / {after[-1]:.1f}  {item['direct']:30} {message[:60]!r} "
                  f"-> {read or 'nothing'}")
        print(f"  average {statistics.mean(before):.2f} / {statistics.mean(after):.2f}")
    print("\nMessages without a wish: what was read")
    wrong = 0
    for message in data["no_wish"]:
        state = understand(bot, reader, message, ChatState()).state
        if state.text or state.use:
            wrong += 1
            print(f"  {message!r} -> {state.text or '-'}, use: {state.use or '-'}")
    print(f"  {wrong} of {len(data['no_wish'])} got something")
    print(f"\nMessages without an AI answer: {reader.missing}")
    if reader.ms:
        ms = sorted(reader.ms)
        print(f"{len(ms)} AI calls. Median {statistics.median(ms):.0f} ms, "
              f"slowest {ms[-1]:.0f} ms.")


if __name__ == "__main__":
    main()
