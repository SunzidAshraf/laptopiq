"""Simulated users: random conversations, checked against the raw rows of the database.

The checker keeps its own list of what the user asked for. It does not use the filters the chatbot
made, so a misread message shows up as a laptop that breaks a condition.

    python -m laptopiq.simulate --conversations 700 --seed 1
"""

from __future__ import annotations

import argparse
import random
import re
import sqlite3
import statistics
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from laptopiq.chat import Assistant, ChatState, Reply

Row = dict[str, Any]
Check = Callable[[Row], bool]
Condition = tuple[str, str, Check]  # the words, what it is about, the test

BRANDS = ("HP", "Dell", "Lenovo", "Asus", "Acer", "MSI")
USES = ("for gaming", "for programming", "for university", "for video editing", "for office work",
        "for travel", "for my mother to watch youtube", "for machine learning", "to play games",
        "for coding", "for students", "for photoshop", "", "", "")
OPENINGS = ("I need a laptop", "laptop", "looking for a laptop", "suggest me a laptop",
            "can you find a laptop", "best laptop", "I want to buy a laptop",
            "hi, I need a laptop", "show me laptops", "which laptop should I buy")


@dataclass
class Report:
    conversations: int = 0
    laptops: int = 0
    kinds: Counter[str] = field(default_factory=Counter)
    ms: list[float] = field(default_factory=list)
    problems: dict[str, list[tuple[Any, ...]]] = field(default_factory=lambda: defaultdict(list))


def _within(name: str, low: float, high: float) -> Check:
    return lambda row: row[name] is not None and low <= row[name] <= high


def _both(first: Check, second: Check) -> Check:
    return lambda row: first(row) and second(row)


def _price(r: random.Random) -> Condition:
    usd = r.choice((400, 500, 600, 750, 900, 1000, 1200, 1500, 2000, 2500))
    words = r.choice((
        "under ${}", "below {} dollars", "max ${}", "budget ${}", "less than {} usd", "up to ${}",
        "my budget is {} dollars", "within ${}", "not more than ${}", "${} max", "at most {}",
        "I can spend {} dollars", "no more than {}$", "{} dollar budget", "I have ${}",
        "${} or less", "around ${}"))
    low, high = (usd * 0.85, usd * 1.15) if words.startswith("around") else (0, usd)
    return words.format(usd), "price", _within("price_usd", low - 1, high + 1)


def _taka(r: random.Random) -> Condition:
    k = r.choice((50, 60, 80, 100, 120, 150))
    words = r.choice(("under {k}k taka", "{n} taka budget", "under {n} tk", "within {c} bdt",
                      "৳{n} max", "{k} hajar taka", "budget {n}", "{k} thousand taka",
                      "{k}k er moddhe"))
    return (words.format(k=k, n=k * 1000, c=f"{k * 1000:,}"), "price",
            _within("price_usd", 0, round(k * 1000 / 122)))


def _ram(r: random.Random) -> Condition:
    gb = r.choice((8, 16, 32))
    words = r.choice(("{}GB RAM", "at least {} gb ram", "{} gigs of ram", "with {}gb memory",
                      "ram {}gb", "{} gb of ram", "minimum {}GB RAM", "{}gb"))
    return words.format(gb), "ram", _within("ram_gb", gb, 1e9)


def _brand(r: random.Random) -> Condition:
    name = r.choice(BRANDS)
    words = r.choice(("only {}", "{}", "from {}", "I prefer {}", "{} brand", "made by {}",
                      "show me {} laptops", "actually {}"))
    return words.format(name), "brand", lambda row: row["brand"] == name


def _not_brand(r: random.Random) -> Condition:
    name = r.choice(BRANDS)
    words = r.choice(("not {}", "no {}", "anything but {}", "except {}", "I don't want {}",
                      "I don't like {}", "avoid {}", "not from {}"))
    return words.format(name), "other brand", lambda row: row["brand"] != name


def _screen(r: random.Random) -> Condition:
    size = r.choice((13, 14, 15, 16, 17))
    words = r.choice(("{} inch", '{}" screen', "{}-inch", "{} inches"))
    return words.format(size), "screen", _within("screen_inches", size - 0.3, size + 0.7)


def _weight(r: random.Random) -> Condition:
    kg = r.choice((1.3, 1.5, 1.8, 2))
    words = r.choice(("under {} kg", "lighter than {}kg", "less than {} kg", "max {} kg",
                      "weight below {} kg"))
    return words.format(kg), "weight", _within("weight_kg", 0, kg)


def _storage(r: random.Random) -> Condition:
    gb, words = r.choice(((512, "512GB SSD"), (1000, "1TB storage"), (1000, "1 tb ssd"),
                          (512, "512 gb storage"), (1000, "at least 1TB"), (250, "256gb ssd")))
    return words, "storage", _within("storage_gb", gb, 1e9)


def _graphics(r: random.Random) -> Condition:
    name = r.choice(("RTX 4060", "RTX 3050", "RTX 4050", "RTX 3060", "RTX 4070"))
    spelled = r.choice((name, name.lower(), name.replace(" ", "")))
    words = r.choice(("with {}", "{}", "{} graphics", "{} gpu"))
    return words.format(spelled), "graphics", lambda row: bool(
        row["gpu"] and re.search(rf"{name}\b(?! Ti)", row["gpu"], re.I))


def _processor(r: random.Random) -> Condition:
    spelled, family = r.choice((("i5", "Core i5"), ("i7", "Core i7"), ("ryzen 7", "Ryzen 7"),
                                ("ryzen 5", "Ryzen 5"), ("intel i5", "Core i5")))
    words = r.choice(("{}", "{} processor", "with {}"))
    return words.format(spelled), "processor", lambda row: row["cpu_family"] == family


def _touch(r: random.Random) -> Condition:
    words, wanted = r.choice((("with touchscreen", 1), ("touch screen", 1), ("no touchscreen", 0)))
    return words, "touchscreen", lambda row: row["touchscreen"] == wanted


def _system(r: random.Random) -> Condition:
    words = r.choice(("windows", "with windows 11", "running windows"))
    return words, "system", lambda row: row["os"] == "windows"


CONDITIONS = (_price, _price, _taka, _ram, _brand, _not_brand, _screen, _weight, _storage,
              _graphics, _processor, _touch, _system)
_REPLACES = {"brand": "other brand", "other brand": "brand"}


def _faults(reply: Reply, wanted: dict[str, tuple[str, Check]], rows: dict[int, Row],
            ) -> list[tuple[str, Any]]:
    """Everything that is wrong with one answer."""
    if reply.kind == "message":
        if "already part" not in reply.text:
            return [("not understood", reply.text[:80])]
        # Nothing new is listed, so what is still on the page has to fit, if anything does.
        possible = any(all(test(row) for _, test in wanted.values()) for row in rows.values())
        cards = [{"id": i, "misses": []} for i in reply.state.shown] if possible else []
    else:
        cards = reply.laptops
    faults: list[tuple[str, Any]] = []
    nearest = any(card["misses"] for card in cards)
    if nearest or not cards:
        if any(all(test(row) for _, test in wanted.values()) for row in rows.values()):
            faults.append(("said nothing fits, but something does",
                           [f.label for f in reply.state.filters]))
    else:
        for card in cards:
            faults += [(f"breaks a condition: {about}", (words, rows[card["id"]]["model"]))
                       for about, (words, test) in wanted.items() if not test(rows[card["id"]])]
    for card in reply.laptops:
        faults += [("wrong fact", (card["model"], name))
                   for name in ("price_usd", "ram_gb", "weight_kg", "gpu", "cpu_name")
                   if card[name] != rows[card["id"]][name]]
    shown = {card["model"] for card in reply.laptops}
    if reply.kind == "results":
        faults += [("names a laptop that is not shown", name)
                   for name in re.findall(r"\*\*(.+?)\*\*", reply.text) if name not in shown]
    return faults


def simulate(bot: Assistant, con: sqlite3.Connection, conversations: int, seed: int) -> Report:
    cursor = con.execute("SELECT * FROM laptops")
    names = [column[0] for column in cursor.description]
    rows = {row[0]: dict(zip(names, row, strict=True)) for row in cursor}
    r, report = random.Random(seed), Report(conversations)
    for _ in range(conversations):
        state, talk = ChatState(), []
        wanted: dict[str, tuple[str, Check]] = {}
        for turn in range(r.randint(1, 4)):
            new: dict[str, tuple[str, Check]] = {}
            for make in r.sample(CONDITIONS, r.randint(1, 3) if turn == 0 else 1):
                words, about, test = make(r)
                if about not in new and _REPLACES.get(about) not in new:
                    new[about] = (words, test)
            said = r.choice((", ", " and ", ", ")).join(words for words, _ in new.values())
            message = (f"{r.choice(OPENINGS)} {r.choice(USES)} {said}" if turn == 0
                       else r.choice(("", "ok ", "and ", "now ", "please ")) + said)
            talk.append(message.lower() if r.random() < 0.3 else message)
            for about in new:
                wanted.pop(_REPLACES.get(about, ""), None)
            if "other brand" in new and "other brand" in wanted:  # 'not Dell', later 'not HP'
                (words, test), (_, before) = new["other brand"], wanted["other brand"]
                new["other brand"] = (words, _both(test, before))
            wanted |= new
            start = time.perf_counter()
            try:
                reply = bot.reply(talk[-1], state)
            except Exception as error:  # a crash is a finding, not the end of the run
                report.problems[f"crash: {type(error).__name__}"].append((list(talk), str(error)))
                break
            report.ms.append(1000 * (time.perf_counter() - start))
            report.kinds[reply.kind] += 1
            report.laptops += len(reply.laptops)
            faults = _faults(reply, wanted, rows)
            for name, detail in faults:
                report.problems[name].append((list(talk), detail))
            if faults:
                break
            state = reply.state
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--conversations", type=int, default=700)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--examples", type=int, default=5, help="examples to print per problem")
    parser.add_argument("--data", type=Path, default=Path("../data/processed"))
    args = parser.parse_args()
    from laptopiq.search.engine import SearchEngine

    engine = SearchEngine.open(args.data)
    report = simulate(Assistant(engine.con, engine), engine.con, args.conversations, args.seed)
    ms = sorted(report.ms)
    print(f"{report.conversations} conversations, {len(ms)} messages, {report.laptops} laptops "
          f"checked. Median {statistics.median(ms):.0f} ms, 95% under "
          f"{ms[int(0.95 * len(ms))]:.0f} ms.")
    if not report.problems:
        print("No problems found.")
    for name, cases in report.problems.items():
        print(f"\n{name}: {len(cases)}")
        for case in cases[:args.examples]:
            print("  ", *case)


if __name__ == "__main__":
    main()
