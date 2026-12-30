"""The conversation: remembers what was asked, applies follow-ups, and explains the answer.

Everything here is fixed rules, so the same conversation always gives the same laptops. A language
model may only reword the final text (see wording.py). It never picks, orders or scores laptops.
The state travels with each message, so the server keeps no chat history.
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, replace
from typing import Any

import pandas as pd

from laptopiq.language import bangla, spelling
from laptopiq.recommend import PROFILES, WEAK_PART, Recommender
from laptopiq.scope import (
    HISTORY_TOPIC,
    ONLY,
    OTHER_BRANDS,
    from_listing,
    from_review,
    is_question,
    outside,
)
from laptopiq.search.concepts import extract
from laptopiq.search.engine import SearchEngine, SearchResult
from laptopiq.search.filters import Filter, matching
from laptopiq.search.query import BDT_PER_USD, ParsedQuery, Preference, parse

SHOWN = 5
MAX_TEXT = 200
# Below 30% of the median price of laptops with the same processor family, RAM and graphics type.
LOW_PRICE = 0.3

# School subjects count only next to a word such as 'class', so 'browser history' is not one.
_SUBJECT = (rf"(?:(?:(?:art|world|modern|ancient) )?history(?: of {HISTORY_TOPIC})?|physics|chemistry|biology|"
            r"math(?:s|ematics)?|statistics|economics|geography|philosophy|psychology|sociology|"
            r"anthropology|(?:english |bangla )?literature|linguistics|english|bangla|law|medicine|medical|nursing|pharmacy|"
            r"politics|political science|social science|science|arts?)")
_SUBJECTS = rf"{_SUBJECT}(?:(?:,? and |,? or |, |,? & | ?/ ?){_SUBJECT})*(?: lab)?"
_LESSONS = (r"(?:class(?:es)?|courses?|lectures?|lessons?|students?|homework|assignments?|"
            r"degrees?|major|stud(?:y|ies)|school|college|university)")

USES = (  # first match wins
    ("machine learning", r"machine learning|deep learning|data scien(?:ce|tist)|\bml\b|"
                         r"\bai (?:work|models?|training|development)|train(?:ing)? models?|"
                         r"neural|tensorflow|pytorch"),
    ("gaming", r"(?:light|casual|small) games?\b|gam(?:ing|es?|er)\b|valorant|\bgta\b|fortnite|"
               r"cyberpunk|esports?|minecraft|roblox|pubg|\bfifa\b|cs ?go|counter[- ]strike|dota|"
               r"league of legends|free fire"),
    ("programming", r"programm(?:ing|er)|coding|\bcode\b|software (?:engineer|develop)\w*|"
                    r"developers?|web dev\w*|computer science|\bcse\b|android studio|"
                    r"(?:learn(?:ing)? )?(?:python|java(?:script)?|c\+\+)(?!\w)|"
                    r"learn(?:ing)? to code"),
    ("creative", r"(?:video|photo) ?edit\w*|\bedit (?:\w+ ){0,2}(?:videos?|photos?|footage|clips)|editing|revit|graphics? design\w*|designing|photoshop|"
                 r"lightroom|premiere(?: pro)?|blender|davinci(?: resolve)?|after effects|"
                 r"photograph\w*|web ?design\w*|3d (?:work|model\w*|render\w*)|render(?:ing)?|architect(?:ure)?|autocad|"
                 r"\bcad\b|designer|content creat\w*|solid ?works|\bdrawing\b|illustrat\w+|"
                 r"animation|engineering|matlab|ansys"),
    ("travel", r"travel(?:l?ing|l?er|s)?|\bflights?\b|flying|commut\w*|on the go"),
    ("business", r"data analy\w+|power ?bi|business|office(?: work)?|excel|spreadsheets?|account(?:ing|s|ant)|(?:small |"
                 r"my )?(?:shop|store)\b|work from home"),
    ("study", rf"\b{_SUBJECTS} {_LESSONS}\b|\b(?:stud(?:y|ies|ying)(?: for)?(?: an?| my| the)?|(?:majoring|{_LESSONS}) (?:in|of|on)) {_SUBJECTS}\b|"
              r"stud(?:y|ies|ying|ents?)|universit(?:y|ies)|college|school|campus|class(?:es)?|"
              r"\buni\b|lectures?|homework|assignments?"),
    ("everyday", r"everyday(?: use)?|daily use|home use|brows(?:e|ing)|netflix|youtube|movies?|"
                 r"facebook|whatsapp|social media|\bnews\b|surfing|basic (?:use|tasks?)|normal use|general use|simple tasks?|emails?"),
)
_CHAT_WORDS = re.compile(
    r"\b(?:ok(?:ay)?|yes|no|now|hey|hi|hello|thanks?|thank|just|only|instead|actually|maybe|what|"
    r"whats|which|how|who|when|where|ones?|options?|those|these|them|this|they|make|made|let|lets|"
    r"tell|mostly|mainly|work|works|because|if|then|there|person|people|he|she|his|her|you|your|"
    r"high[- ]?end|top|suitable|purpose|main|everything|anything|all|more|much|please|go|going|"
    r"thing|things|way|day|used|run|running|good|prefer|preferably|also|between|other|into|ideal|"
    r"heavy|tasks?|not|help|vs|versus|better|enough|lots?|too|settings|old|slow|fine|parts?|"
    r"expensive|"
    r"difference|different|hate|dislike|want|second hand|refurbished|price|today|under|like|dear|"
    r"sir|"
    r"need|uses?|mother|father|mom|dad|brother|sister|son|daughter|wife|husband|friend|kid|"
    r"processors?|cards?|minimum|pro|compare|comparison|reviews?|weight|must|mujhe|chahiye|"
    r"max(?:imum)?|each|even|evening|morning|hours?|documents?|freelanc\w+|replace|taking|notes?|died|flexible|reads?|amr|similar|videos?|issue|could|would|should|know|got|get|why|does|did|has|have|any|show|give|find|see|"
    r"without|last|first|second|two|three|over|out|always|never|times?|after|before|during|again|"
    r"every|while|up|down|off|since|until|ago|later|yet|still|here|there|home|left|own|next|"
    r"er|spend|brand|most|possible|[a-z]{3,}ly|both|years?|degree|slot|slim(?= \d)|uncle|aunt|"
    r"cousin|machine|learn|stuff|smth|thats|pay|usable|reliable|port|friendly|nothing|team|less|"
    r"sort|least|software|decent|ultrabook|ssd|ram|"
    r"something|someone|really|choose|pick|suggestions?|available|bangladesh|dhaka|play(?:ing)?|"
    r"watch(?:ing)?|"
    r"ami|amar|ekta|chai|lagbe|jonno|moddhe|valo|bhalo|kinbo|kinte|dorkar|bhai|vai|please)\b|'s\b|"
    r"'d\b", re.I)
# Everyday words for things reviewers name differently.
_KNOWN = {"ecc", "sim", "library", "photos", "music", "electricity", "finger", "unlock", "sunlight", "charger",
          "silent", "durable", "sturdy", "loud", "noisy", "typing", "calls", "meetings", "hinge"}
_HELP = ("Tell me what you need in your own words: what you'll use it for, your budget in dollars "
         "or taka, and anything you care about, such as weight, screen size or a quiet fan.")
_STARTERS = ("Gaming laptop under $1000", "Light laptop for university under 80000 taka",
             "Quiet laptop for programming with 16GB RAM")

_ASKED = (  # what a question about one laptop can be about
    (r"who (?:makes?|made)|what brand|which brand", "brand", "It is made by {}.", "maker"),
    (r"weigh\w*|heavy|light(?! (?:gam|use|work|edit))", "weight_kg", "It weighs {:.3g} kg.", "weight"),
    (r"price|cost|how much(?! (?:ram|memory|storage|ssd|battery))", "price", "It is listed at {}.", "price"),
    (r"\bram\b|memory", "ram_gb", "It has {:g} GB of RAM.", "RAM"),
    (r"storage|ssd", "storage_gb", "It has {:,.0f} GB of storage.", "storage"),
    (r"battery", "battery_wh", "Its battery holds {:g} Wh. Hours of use are not in my data.",
     "battery size"),
    (r"touch", "touchscreen", "Touchscreen: {}.", "touchscreen"),
    (r"refresh|\bhz\b", "refresh_hz", "Its screen refreshes at {:g} Hz.", "refresh rate"),
    (r"oled|\bips\b|panel|matte?|glossy", "panel_type", "Its screen type: {}.", "screen type"),
    (r"screen|display|inch", "screen_inches", "It has a {:g} inch screen.", "screen size"),
    (r"graphics|\bgpu\b", "gpu", "Its graphics: {}.", "graphics"),
    (r"processor|\bcpu\b|chip", "cpu_name", "Its processor: {}.", "processor"),
)

# 'Which of these is the lightest?': words, value, higher is better, what it is called, how it is shown
_BEST = (
    (r"cheap(?:est|er)|least expensive|lowest price", "price_usd", False, "cheapest", "${:,.0f}"),
    (r"light(?:est|er)|least heavy|easiest to carry", "weight_kg", False, "lightest", "{:.3g} kg"),
    (r"(?:most|more|highest|biggest) (?:ram|memory)", "ram_gb", True, "one with the most RAM",
     "{:g} GB"),
    (r"(?:most|more|biggest|largest) storage", "storage_gb", True, "one with the most storage",
     "{:,.0f} GB"),
    (r"(?:biggest|bigger|largest|larger)(?: screen| display)?(?! battery)", "screen_inches", True,
     "one with the biggest screen", "{:g} inches"),
    (r"small(?:est|er)(?: screen| display)?", "screen_inches", False,
     "one with the smallest screen", "{:g} inches"),
    (r"(?:best|longest|biggest|better|good) battery\w*(?: life)?", "battery_wh", True,
     "one with the biggest battery", "{:g} Wh"),
    (r"(?:best|better|sharpest|nicest) (?:screen|display)", "display", True,
     "one with the best display score", "{:.0f}/100"),
    (r"(?:best|better|strongest|fastest) (?:graphics|gpu)", "graphics", True,
     "one with the strongest graphics", "{:.0f}/100"),
    (r"fast(?:est|er)|most powerful|strongest|(?:best|fastest) (?:processor|cpu|performance)",
     "processor", True, "one with the strongest processor", "{:.0f}/100"),
    (r"best|better|recommend|should i (?:buy|get|choose|pick)|would you (?:buy|get|choose|pick)",
     "score", True, "best fit", "{:.0f}/100"),
)
_SHOP = (r"\bwhere (?:can|do|to|could|should)\b.*\b(?:buy|get|find|order)\b|\bin stock\b|"
         r"\bavailab\w+|"
         r"\bwarranty\b|\bdeliver\w*|\bsecond[- ]hand\b|\brefurbished\b|\bused laptops?\b|"
         r"\b(?:current|today'?s|latest) prices?\b|\bemi\b|\binstal?lments?\b|\bdiscounts?\b")
_SHOP_ANSWER = ("I only know specs, listed prices and reviews from my dataset. Shops, stock, "
                "warranty, "
                "used laptops and today's prices are not in it, so please check those with a "
                "seller.")
_GENERAL = (r"^(?:what(?:'s| is| are)|is|are|do i need|should i)\b.*\b(?:difference|enough|better|"
            r"worth|"
            r"necessary|mean)\b")

_REMOVE = {
    r"brands?|makers?": ("brand", "model"),
    r"price|budget|cost|money": ("price_usd",),
    r"ram|memory": ("ram_gb",),
    r"storage|ssd": ("storage_gb",),
    r"weight": ("weight_kg",),
    r"screen(?: size)?|size|display": ("screen_inches", "resolution_height", "panel_type",
                                       "refresh_hz"),
    r"graphics(?: cards?)?|gpu": ("gpu", "gpu_type", "gpu_vram_gb"),
    r"processor|cpu": ("cpu_family", "cpu_maker", "cpu_name", "intel_generation"),
    r"os|operating system|system": ("os",),
    r"reviews?|opinions?": ("text",),
}
# Naming one of these replaces the others: 'MacBook' after 'only HP' means no longer HP.
_RELATED = ({"brand", "model"}, {"gpu", "gpu_type"},
            {"cpu_family", "cpu_maker", "cpu_name", "intel_generation"})
_ORDINALS = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3,
             "4th": 3, "fifth": 4, "5th": 4, "last": -1}


@dataclass(frozen=True)
class ChatState:
    filters: tuple[Filter, ...] = ()
    preferences: tuple[Preference, ...] = ()
    text: str = ""  # opinions to look for in reviews
    use: str | None = None
    by_price: bool = False
    ignore_price: bool = False  # 'more powerful' stops rewarding a low price
    taka: bool = False
    shown: tuple[int, ...] = ()  # laptops in the latest list, for 'the second one'
    seen: tuple[str, ...] = ()  # product lines already listed, for 'show more'
    focus: int | None = None  # the laptop talked about last, for 'it'

    @property
    def empty(self) -> bool:
        return not (self.filters or self.preferences or self.text or self.use)


@dataclass(frozen=True)
class Hints:
    """What an AI model read in a message. Only names from fixed lists, see reading.py."""

    topics: tuple[str, ...] = ()
    use: str | None = None


@dataclass
class Reply:
    kind: str  # message, results, details or comparison
    text: str
    state: ChatState
    laptops: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    trace: dict[str, Any] = field(default_factory=dict)
    written_by: str = "rules"
    unread: str = ""  # words that the rules could not use


def _join(items: Iterable[str], word: str = "and") -> str:
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}" \
        if items else ""


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


# 'tell me about it', 'show me the details', 'describe this laptop'
_ABOUT_IT = (r"(?:please |ok |and |so |can you )*(?:(?:tell|show|give) me|describe|see|show)?(?: more| all| some| "
             r"the| full| its)*(?: ?(?:details?|info(?:rmation)?|specs?|specifications?))?(?: ?(?:about|of|on|for))?"
             r"(?: ?(?:it|this|that)(?: one| laptop)?)[\s.!?]*"
             r"|(?:(?:show|give|tell|see)(?: me)? )?(?:the |more |full |all )*(?:details?|specs?|specifications?)"
             r"[\s.!?]*")
# The laptop is named only to describe another one.
_NOT_ITSELF = (r"\b(?:like|similar|than|instead|alternatives?|my|own|replac\w+|except|without|not|no|"
               r"cheaper|lighter|exclude|remove)\b")


def unusually_low_prices(con: sqlite3.Connection) -> set[int]:
    data = pd.read_sql_query("SELECT id, price_usd, cpu_family, ram_gb, gpu_type FROM laptops", con)
    alike = data.groupby(["cpu_family", "ram_gb", "gpu_type"], dropna=False)["price_usd"]
    low = (data["price_usd"] < LOW_PRICE * alike.transform("median")) & (
        alike.transform("count") >= 5)
    return {int(i) for i in data.loc[low, "id"]}


def _plain(name: str) -> str:
    """'HP Victus 15-fa1319TX (8C5M1PA)' -> 'hp victus 15 fa1319tx 8c5m1pa'"""
    return " ".join(re.findall(r"[a-z0-9+]+", name.lower()))


class Assistant:
    def __init__(self, con: sqlite3.Connection, engine: SearchEngine,
                 min_mentions: int = 12) -> None:
        """A word counts as an opinion when at least `min_mentions` reviews use it."""
        self._con = con
        self._engine = engine
        self._low = unusually_low_prices(con)
        self._recommender = Recommender(con, distrust_price=self._low)
        self._real_words = {
            w for row in con.execute("SELECT pros, cons, summary FROM reviews")
            for w in re.findall(r"[a-z]+", " ".join(t or "" for t in row).lower())}
        for (model,) in con.execute("SELECT model FROM laptops"):  # 'PenBook' is not a mistake
            self._real_words.update(re.findall(r"[a-z]+", model.lower()))
        # A public demo holds short labels instead of review text, so it must not call them quotes.
        about = dict(con.execute("SELECT key, value FROM dataset_meta"))
        self.labels_only = about.get("review_text") == "labels"
        self._real_words.update(about.get("words", "").split())
        words: Counter[str] = Counter()
        for (pros,) in con.execute("SELECT pros FROM reviews"):
            words.update(set(re.findall(r"[a-z]+", (pros or "").lower())))
        self._chip_names = {
            t for (name,) in con.execute("SELECT DISTINCT cpu_name FROM laptops WHERE cpu_name "
                "NOT NULL")
            for t in re.findall(r"[a-z0-9]+", name.lower())}
        self._unknown_names = OTHER_BRANDS - self._real_words
        self._opinion_words = {w for w, n in words.items() if n >= min_mentions and len(w) > 2} | _KNOWN
        # '7840HS' names one processor, 'Strix' one series.
        self._cpu_codes = {
            t for (name,) in con.execute("SELECT DISTINCT cpu_name FROM laptops WHERE cpu_name "
                "NOT NULL")
            for t in re.findall(r"[a-z0-9]+", name.lower()) if re.fullmatch(r"(?=.*\d)[a-z0-9]{4,}", t)}
        series: Counter[str] = Counter()
        for (model,) in con.execute("SELECT model FROM laptops"):
            series.update(set(re.findall(r"[a-z]{4,}", model.lower())))
        self._model_words = {w for w, n in series.items() if n >= 3} - self._opinion_words - {
            "laptop", "notebook", "core", "intel", "ryzen", "windows", "inch", "gaming", "business"}
        self._model_codes = {
            t for (model,) in con.execute("SELECT DISTINCT model FROM laptops")
            for t in re.findall(r"[a-z0-9]+", model.lower())
            if re.fullmatch(r"(?!20[12]\d$)(?:\d{4}|(?=.*\d)(?=.*[a-z])[a-z0-9]{2,})", t)
            and not re.match(r"(?:ddr|rtx|gtx|gen)\d|\d+(?:gb|tb|hz|in|inch|k)$|[im]\d$|usb", t)}

        self._m_names = {t for (model,) in con.execute("SELECT model FROM laptops")  # 'Alienware m15'
                         for t in re.findall(r"\bm\d{1,2}\b", model.lower())}
        self._full_names: dict[str, int] = {}
        for laptop, model in con.execute("SELECT id, model FROM laptops ORDER BY id"):
            self._full_names.setdefault(_plain(model), laptop)

    @property
    def count(self) -> int:
        return int(self._con.execute("SELECT count(*) FROM laptops").fetchone()[0])

    @property
    def meaning_on(self) -> bool:
        return self._engine.meaning_on

    # ---- understanding -------------------------------------------------------------------------

    def reply(self, message: str, state: ChatState | None = None,
              hints: Hints | None = None) -> Reply:
        state = state or ChatState()
        text = bangla(re.sub(r"\s+", " ", message).strip())
        text, notes = spelling(text, self._real_words)
        reply = self._reply(text, state, hints)
        reply.notes = [*notes, *reply.notes]
        return reply

    def _reply(self, text: str, state: ChatState, hints: Hints | None = None) -> Reply:
        if not text:  # a filter was removed on the page
            return self._results(state, []) if not state.empty else self._welcome(state)
        low = text.lower()
        if re.search(r"\b(?:start over|start again|reset|clear (?:all|everything)|new search|"
                     r"forget "
                     r"everything)\b", low):
            rest = re.sub(r"(?:start over|start again|reset|clear (?:all|everything)|new search|"
                          r"forget everything)", " ", text, flags=re.I)
            fresh = self._refine(rest, ChatState(), quiet=True)
            return fresh or Reply("message", f"Done, starting fresh. {_HELP}", ChatState(),
                                  suggestions=list(_STARTERS))
        if re.fullmatch(r"(?:hi|hii+|hello|hey|salam|assalamu? ?alaikum|good (?:morning|evening|"
                        r"afternoon)|help|what can you do|how does this work)[\s!.?]*", low):
            return self._welcome(state)
        if re.fullmatch(r"(?:ok(?:ay)?[, ]*)?(?:thanks?|thank you|thx|great|perfect|nice|cool|bye)"
                        r"(?: (?:you|so much|a lot|very much|bye))*[\s!.]*", low):
            return Reply("message", "You're welcome! Tell me if you want to change anything or "
                         "compare two of them.", state, suggestions=self._follow_ups(state))
        if re.fullmatch(r"(?:(?:so )?what (?:did i|am i|have i|are you|are my) .*|(?:show )?my "
                        r"(?:search|filters|conditions)|summary)[\s?.!]*", low) and not state.empty:
            return Reply("message", self._summary(state), state,
                         suggestions=self._follow_ups(state))
        if re.search(r"\bwho (?:are|made|built|created) you\b|\bare you (?:an? )?(?:ai|bot|robot|"
                     r"human|real|"
                     r"chat ?gpt)\b|\byour name\b", low):
            return Reply("message", "I'm LaptopIQ, a chatbot for choosing laptops. I follow fixed "
                                    "rules "
                         f"and search {self.count:,} laptops, so I only know what is in that "
                         f"data.", state,
                         suggestions=self._follow_ups(state))
        if re.fullmatch(r"(?:please )?(?:go back|undo|back|previous)(?: one step)?[\s.!?]*", low):
            return Reply("message", "I can't go back a step, but you can remove any condition "
                                    "above the "
                         "message box, or say for example “any price”.", state,
                         suggestions=self._follow_ups(state))
        if not state.empty and re.fullmatch(
                r"(?:(?:ok(?:ay)?|yes|yeah|sure|please|go ahead|so|then|and|just)[\s,]*)*(?:show|see|list|find|"
                r"search)(?: (?:me|them|it|the|results?|laptops?|again|please|then))*[\s.!?]*", low):
            return self._results(state, [])
        if re.search(_SHOP, low) and not self._understood(re.sub(_SHOP, " ", text, flags=re.I)):
            return Reply("message", _SHOP_ANSWER, state, suggestions=self._follow_ups(state))
        if counted := self._counts(text, low, state):
            return counted
        if answer := outside(text, *self._names(text, low, state)):
            return Reply("message", answer, state, suggestions=self._follow_ups(state)
                         if state.shown else list(_STARTERS))
        if found := self._by_full_name(low, state):
            return found
        if missing := [w for w in re.findall(r"[a-z0-9]+", low) if w in self._unknown_names or (
                re.fullmatch(r"m\d{1,2}", w) and w not in self._chip_names and (
                    w not in self._m_names or re.search(r"\b(?:apple|mac\w*|chip)\b", low)))]:
            names = _join([w.upper() if len(w) < 4 else w.title() for w in dict.fromkeys(missing)], "or")
            rest = re.sub(rf"\b(?:{'|'.join(missing)})\b", " ", text, flags=re.I)
            sorry = f"I have no {names} laptops in my data."
            if not self._understood(rest):
                return Reply("message", f"{sorry} I can look for something similar from another "
                    f"maker: "
                             "tell me your use and budget.", state, suggestions=self._follow_ups(state)
                             if state.shown else list(_STARTERS))
            found = self._refine(rest, state, hints=hints)
            assert found is not None
            found.notes = [sorry, *found.notes]
            return found
        if state.shown:
            if found := self._about_the_list(text, low, state):
                return found
            picked = self._pointed_at(low, state)
            if re.search(r"\b(?:vs|versus)\b", low) and not picked and not self._understood(text) \
                    and not self._names(text, low, state)[1]:
                return Reply("message", f"I don't know the answer to that. {ONLY}", state,
                             suggestions=self._follow_ups(state))
            if re.search(r"\bcompar\w*|\bvs\b|\bversus\b|difference", low) and (
                    picked or not self._understood(text)):
                return self._compare(picked if len(picked) > 1 else list(state.shown[:3]), state)
            if len(picked) == 1:
                return self._details(picked[0], state, low)
            if re.search(r"^(?:but |and )?(?:why|tell me more|more (?:info|details)|explain)\b", low) \
                    or re.fullmatch(_ABOUT_IT, low):
                return self._details(self._focus(state), state)
            if re.fullmatch(r"(?:can you )?(?:show|see|give)?(?: me)? ?(?:some |any )?(?:more|"
                            r"others?"
                            r"|next|other options|more options|different ones|(?:some|"
                            r"any)thing else|another one)(?: laptops?| ones| "
                            r"options)?(?: please)?[\s.?!]*", low):
                return self._results(state, [], more=True)
        found = self._refine(text, state, hints=hints)
        assert found is not None
        return found

    def _by_full_name(self, low: str, state: ChatState) -> Reply | None:
        """'Tell me about the HP Victus 15-fa1319TX', also when that laptop is not on the page."""
        text = f" {_plain(low)} "
        names = [n for n in self._full_names if f" {n} " in text]
        names = [n for n in names if not any(n != other and f" {n} " in f" {other} " for other in names)]
        if not names:
            return None
        rest = text
        for name in names:
            rest = rest.replace(f" {name} ", " ")
        wish = parse(rest)
        if wish.filters or wish.preferences or re.search(_NOT_ITSELF, rest):
            return None  # a search, such as 'something like the … under $900'
        laptops = [self._full_names[n] for n in names]
        on_page = tuple(i for i in state.shown if i not in laptops)
        # At the end, so that 'the first one' still means what is first on the page.
        state = replace(state, shown=(*on_page[:10 - len(laptops[:3])], *laptops[:3]))
        if len(laptops) > 1:
            return self._compare(laptops[:3], state)
        line = any(f" {names[0]} " in f" {n} " for n in self._full_names if n != names[0])
        if line and not re.search(r"\b(?:about|details?|describe|explain|is|are|does|has|how|why)\b", rest):
            return None  # 'HP Victus 15' alone is a product line
        if use := self._use(rest)[0]:
            state = replace(state, use=use)
        return self._details(laptops[0], state, rest.strip())

    def _counts(self, text: str, low: str, state: ChatState) -> Reply | None:
        """'How many are from Asus?', 'which brands do you have?': counted in the database."""
        answer = ""
        if re.search(r"\bhow many brands\b|\b(?:which|what) brands? (?:do you|are (?:there|in)|is (?:the )?"
                     r"most common)|\bmost common brand\b", low):
            rows = self._con.execute(
                "SELECT brand, count(*) FROM laptops GROUP BY brand ORDER BY 2 DESC").fetchall()
            answer = (f"My data has {len(rows)} brands. The most common: "
                      f"{_join(f'{b} ({n:,})' for b, n in rows[:6])}.")
        elif re.search(r"\bhow many (?:\w+ ){0,3}(?:laptops|models|notebooks)\b|\bhow many (?:are|do you have|"
                       r"of (?:them|these|those))\b", low) and not re.search(
                           r"\bsold|\bsell|\bpeople|\bowns?\b|\bit\b", low):
            query = parse(text)
            if query.filters:
                found = matching(self._con, query.filters)
                answer = (f"My data has {len(found.ids):,} laptops with: "
                          f"{'; '.join(f.label for f in query.filters)}.")
            elif re.search(r"(?:laptops|models|notebooks)(?: (?:do you have|are there|in (?:your|the) \w+|"
                           r"in total|you have))*\W*$", low):
                answer = f"My data has {self.count:,} laptops."
        return Reply("message", answer, state, suggestions=self._follow_ups(state) if state.shown
                     else list(_STARTERS)) if answer else None

    def _names(self, text: str, low: str, state: ChatState) -> tuple[bool, bool]:
        """Can the question be about a laptop on the page, and does it name a brand or model?"""
        named = any(f.field in ("brand", "model") for f in parse(text).filters)
        if re.search(r"\b(?:enough|better|worth|necessary|need)\b", low) and self._understood(text):
            named = True  # 'is 8 GB enough for programming?' can be searched, with a note
        words = set(re.findall(r"[a-z0-9]{3,}", low))
        on_page = {w for i in state.shown for w in re.findall(r"[a-z0-9]{3,}", self.row(i)["model"].lower())}
        return bool(state.shown), named or bool(words & on_page)

    @staticmethod
    def _focus(state: ChatState) -> int:
        return state.focus if state.focus in state.shown and state.focus else state.shown[0]

    @staticmethod
    def _summary(state: ChatState) -> str:
        parts = [f.label for f in state.filters] + [f"prefer {p.name}" for p in state.preferences]
        if state.use:
            parts.insert(0, f"for {PROFILES[state.use].label}")
        if state.text:
            parts.append(f"reviews mention: {state.text}")
        return f"You are looking for a laptop with these conditions: {'; '.join(parts)}."

    def _about_the_list(self, text: str, low: str, state: ChatState) -> Reply | None:
        """'Which is the lightest?', 'is it good for gaming?', 'tell me about the Lenovo'."""
        cards = [self.card(i, state) for i in state.shown]
        if len(cards) > 1 and re.search(r"^(?:and |so |ok )*(?:which|what|who)\b|\bof (?:these|"
            r"them|"
                                        r"those)\b|\bamong\b", low):
            for pattern, name, highest, title, shape in _BEST:
                if not (m := re.search(rf"\b(?:{pattern})\b", low)):
                    continue
                if self._understood(text[:m.start()] + text[m.end():]):
                    return None  # a new request, such as 'which laptop is best for gaming'
                rest = re.sub(rf"\b(?:{pattern})\b", " ", text, flags=re.I)
                if self._opinion(parse(rest).text)[1] and not self._names(rest, rest.lower(), state)[1]:
                    return None  # 'which bank gives the best rate'
                return self._best_of(cards, state, name, highest, title, shape)
        if re.fullmatch(r"(?:and )?(?:how (?:much|many|big|heavy)|what|what'?s|what is)(?: the|"
                        r" kind of)? ?"
                        r"(?:ram|memory|storage|weight|battery|screen(?: size)?|processor|cpu|gpu|"
                        r"price|"
                        r"graphics(?: card)?|refresh rate)?[\s?.!]*", low) and len(low.split()) > 1:
            return self._details(self._focus(state), state, low)
        if re.search(r"^(?:and |but |so )*(?:is|does|has|can|will|how|what|who|when)\b.*\b(?:it|"
                     r"its|"
                     r"this one|that one)\b|^(?:and )?its\b|^(?:and |but |so )*(?:is|are|does|do|"
                     r"how is|"
                     r"how are|how good (?:is|are)|how long do(?:es)?) the (?:battery|screen|"
                     r"display|keyboard|"
                     r"speakers?|webcam|touch ?pad|fans?|build|ports?)\b", low):
            use, _ = self._use(text)
            if use:
                state = replace(state, use=use)
            asked = any(re.search(pattern, low) for pattern, *_ in _ASKED)
            if use or asked or from_review(low, [], [], False, strict=True) or not self._understood(text):
                picked = self._pointed_at(low, state)  # 'how is the battery of the second one?'
                return self._details(picked[0] if len(picked) == 1 else self._focus(state), state, low)
        if re.search(r"\b(?:about|details?|more on|explain|why|is|does|how)\b", low) \
                and not re.search(r"\b(?:what|how) about\b", low):
            asked_words = set(re.findall(r"[a-z0-9]{2,}", low))
            hits = [len(asked_words & set(re.findall(r"[a-z0-9]{2,}", c["model"].lower())))
                    for c in cards]
            if max(hits) and hits.count(max(hits)) == 1:
                card = cards[hits.index(max(hits))]
                known = set(_plain(f"{card['model']} {card['cpu_name']} {card['gpu']}").split())
                other = {w for w in asked_words - known if w in self._model_words or (
                    w in self._model_codes and not w.isdigit())}
                if not other:  # 'the MSI Katana' is not the MSI Cyborg on the page
                    return self._details(card["id"], state, low)
        return None

    def _best_of(self, cards: list[dict[str, Any]], state: ChatState, name: str, highest: bool,
                 title: str, shape: str) -> Reply:
        def value(card: dict[str, Any]) -> float | None:
            if name == "score":
                return card["fit"]["score"]
            if name in ("graphics", "processor", "display"):
                return self._recommender.part(card["id"], name)
            return card[name]
        known = [(v, c) for c in cards if (v := value(c)) is not None]
        if not known:
            return Reply("message", "I can't tell: my data doesn't have that for any of these.", state,
                         suggestions=self._follow_ups(state))
        best = (max if highest else min)(v for v, _ in known)
        winners = [c for v, c in known if v == best]
        names = _join(f"**{c['model']}**" for c in winners[:3])
        purpose = f" for {winners[0]['fit']['label']}" if name == "score" else ""
        text = (f"the {title}{purpose} is the {names}" if len(winners) == 1
                else f"{names} share first place")
        text = f"Of these {len(cards)}, {text} ({shape.format(best)})."
        if missing := len(cards) - len(known):
            text += f" I don't have that information for {missing} of them."
        if name == "battery_wh":
            text += " That is the battery size. How long it lasts also depends on the laptop."
        return Reply("details", text, replace(state, focus=winners[0]["id"]), winners[:3],
                     suggestions=self._follow_ups(state, "details"))

    def _understood(self, text: str) -> bool:
        query = parse(text)
        return bool(query.filters or query.preferences) or any(
            re.search(pattern, text, re.I) for _, pattern in USES)

    @staticmethod
    def _pointed_at(low: str, state: ChatState) -> list[int]:
        """Positions such as 'the second one', '#3', 'first two' or '1 and 3'."""
        count = len(state.shown)
        if m := re.search(r"\b(?:first|top) (two|three|four|2|3|4)\b", low):
            return list(state.shown[:{"two": 2, "three": 3, "four": 4}.get(m[1]) or int(m[1])])
        places = []
        words = "|".join(_ORDINALS)
        for m in re.finditer(rf"\b({words})\b(?! (?:laptop )?(?:for|time|year))|"
                             r"(?:#|number |no\.? |option |laptop )(\d)\b", low):
            places.append(_ORDINALS[m[1]] if m[1] else int(m[2]) - 1)
        if "compar" in low and not places:
            places = [int(n) - 1 for n in re.findall(r"\b([1-9])\b", low)]
        found = [state.shown[p] for p in places if -1 <= p < count]
        return list(dict.fromkeys(found))

    @staticmethod
    def _use(text: str) -> tuple[str | None, list[str]]:
        """The main use that was named, and the others, or the ones that were ruled out."""
        wanted, ruled_out = [], []
        for name, pattern in USES:
            for m in re.finditer(pattern, text, re.I):
                no = re.search(r"\b(?:not|no|non|without|never|don'?t)[\s-]+(?:(?:for|need|want|"
                               r"like|"
                               r"interested in|into|looking for|care about|a|an|any|really|play|"
                               r"do) )*$",
                               text[:m.start()], re.I)
                (ruled_out if no else wanted).append(name)
            text = re.sub(pattern, " ", text, flags=re.I)
        wanted = list(dict.fromkeys(wanted))
        return (wanted[0], wanted[1:]) if wanted else (None, ruled_out)

    def _refine(self, text: str, old: ChatState, quiet: bool = False,
                hints: Hints | None = None) -> Reply | None:
        """Read new conditions and add them to the old ones. New ones win."""
        notes: list[str] = []
        state = replace(old, seen=())
        # 'What about 600?', or just '600'
        text = re.sub(r"^(?:ok(?:ay)?|and|so|or|then|well|maybe|hmm)?[\s,]*(?:what|how) about\b", " ",
                      text, flags=re.I)
        before = r"^\W*(?:(?:ok(?:ay)?|and|or|maybe|now|just|say|make it|please|actually|then|even)[\s,]+)*"
        after = r"(?:\s+(?:is|would be) (?:also )?(?:ok(?:ay)?|fine|good|possible))?(?:\s+(?:then|please))?\W*$"
        if any(f.field == "ram_gb" for f in state.filters):  # 'ok then 32' after '64 GB RAM'
            text = re.sub(before + r"(4|8|12|16|24|32|48|64|96|128)" + after, r"\1 gb ram", text, flags=re.I)
        text = re.sub(before + r"(\d{3,7})(\s*(?:usd|dollars?|taka|tk|bdt))?" + after, r"under \1\2", text, flags=re.I)
        if any(f.field == "price_usd" for f in state.filters):  # 'under 50' after 'under 100'
            text = re.sub(r"\b(under|below|max|less than|over|above) (\d{2,3})(?=\W*$)", r"\1 $\2", text,
                          flags=re.I)
        money = (r"\b(?:price|money|budget|cost)(?: is| does| do)?(?: ?not|n'?t| no) (?:matter|"
                 r"object|an? "
                 r"(?:issue|problem))\b|\b(?:no|unlimited) budget(?: limit)?\b|"
                 r"\bbudget (?:is )?(?:no|not an) (?:issue|problem|limit)\b")
        if re.search(money, text, re.I):
            text = re.sub(money, " any price ", text, flags=re.I)
            state = replace(state, ignore_price=True, by_price=False)
        text = re.sub(r"\b(?:sort|order)(?:ed)? by weight\b|\blightest first\b|\bhalka\b", "light laptop", text,
                      flags=re.I)
        both = (r"\b(?:mac(?:book|os)?s?|apple) or (?:a )?windows\b|"
                r"\bwindows or (?:a )?(?:mac(?:book|os)?s?|apple)\b")
        if re.search(both, text, re.I):
            text = re.sub(both, " ", text, flags=re.I)
            notes.append("I searched both Macs and Windows laptops. Say “only MacBooks” or “only "
                         "Windows” to choose.")
        text = re.sub(r"\b(?:my|our) (?:(?:old|current|last|previous|existing) )?"  # not a wish
                      r"(?:mac(?:book)?(?: air| pro)?|thinkpad|dell|hp|asus|acer|lenovo|toshiba|chromebook)\b"
                      r"(?! budget)", " ", text, flags=re.I)
        text = re.sub(r"\bsmall (?=office|business|company|shop|team)", " ", text, flags=re.I)
        text = re.sub(r"\btouch[- ]typ(?=ing|ist|e)", "typ", text, flags=re.I)
        text, state = self._removals(text, state)
        text, state = self._relative(text, state)
        text = re.sub(r"\b(?:sort|order)(?:ed)? by (?:the )?(?:lowest )?price\b|\b(?:cheapest|"
                      r"lowest price)"
                      r" first\b|\blow(?:est)? to high(?:est)?\b", "cheapest", text, flags=re.I)
        text = re.sub(r"\b(?:the )?(?:cheapest|lowest price)(?: one)?\b", " ", text, flags=re.I) \
            if (cheapest := re.search(r"\b(?:cheapest|lowest price)\b", text, re.I)) else text
        if cheapest:
            state = replace(state, by_price=True)
        power = (r"\b(?:(?:more |most |very )?powerful|faster|better performance|stronger|"
                 r"fastest)(?! than)\b")
        if re.search(power, text, re.I):
            text = re.sub(power, " ", text, flags=re.I)
            state = replace(state, ignore_price=True, by_price=False)
        use, others = self._use(text)
        if use:
            state = replace(state, use=use, by_price=bool(cheapest))
            if others:
                notes.append(f"You named more than one use. The scores are for "
                             f"{PROFILES[use].label}. "
                             f"Say “for {PROFILES[others[0]].label}” to switch.")
        elif state.use in others:
            state = replace(state, use=None)  # 'not for gaming'
        rest, concepts = extract(text)
        if hints:
            dropped = set(old.text.split(", ")) - set(state.text.split(", "))  # 'forget the quiet part'
            read = [t for t in hints.topics if t not in dropped]
            concepts += [t for t in read if t not in concepts]
            if hints.use and not (use or others or state.use):
                state = replace(state, use=hints.use)
                read.append(f"for {PROFILES[hints.use].label}")
            if read:
                notes.append(f"AI read your message as: {', '.join(read)}. Remove a tag if that "
                             f"is wrong.")
        query = parse(self._keep_names(rest))
        notes += query.notes
        if query.taka:  # show the amount that was typed, not only the converted one
            query.filters = [
                replace(f, label=f"{f.label} (৳{round(f.value * BDT_PER_USD, -2):,.0f})")
                if f.field == "price_usd" else f for f in query.filters]
        state = self._merge(state, query)
        if state.use and "price-performance ratio" in concepts:
            concepts.remove("price-performance ratio")  # reviews are not needed for this
            state = replace(state, ignore_price=False)
            notes.append("“Value” is already in the score: a low price earns points.")
        opinion, unused = self._opinion(query.text)
        old_parts = [p for p in state.text.split(", ") if p]
        parts = list(dict.fromkeys([*old_parts, *concepts, *([opinion] if opinion else [])]))
        if parts != old_parts:
            state = replace(state, text=", ".join(parts)[:MAX_TEXT], by_price=bool(cheapest))
        codes = [] if re.search(r"\b(?:vs|versus)\b", text, re.I) else [
            c for c in re.findall(r"[a-z0-9]+", query.text.lower()) if c in self._model_codes]
        if codes or any(f.field in ("brand", "model") for f in query.filters):
            state = replace(state, filters=tuple(  # another laptop is meant now
                f for f in state.filters if not f.label.startswith("Model name")))
        if codes:
            for code in dict.fromkeys(codes):
                item = Filter("model", "contains", (code,), f"Model name: {code.upper()}", code)
                state = replace(state, filters=(*state.filters, item))
        named = [w for w in query.text.split() if w.lower() in self._model_words] if any(
            f.field in ("brand", "model") for f in query.filters) else []
        extra = [Filter("cpu_name", "contains", (w,), f"Processor: {w.upper()}", w)
                 for w in re.findall(r"[a-z0-9]+", query.text.lower()) if w in self._cpu_codes]
        extra += [Filter("model", "contains", (w,), f"Model name: {w}", w) for w in named]
        if extra:
            # '7840HS' after 'Core i7' replaces it. 'i7-13700H' in one message keeps both.
            new_cpu = any(e.field == "cpu_name" for e in extra)
            keep = [f for f in state.filters if not new_cpu or f in query.filters or f.field not in (
                "cpu_name", "cpu_family", "cpu_maker", "intel_generation")]
            state = replace(state, filters=(*keep, *extra))
            used = {str(f.value[0]).lower() for f in extra}
            unused = " ".join(w for w in unused.split() if w.lower() not in used)
        changed = self._summary(state) != self._summary(old) or (
            state.by_price, state.ignore_price) != (old.by_price, old.ignore_price)
        sorry = ""
        if unused and changed and not hints:
            about_laptops = re.search(r"\b(?:laptops?|notebooks?|macbooks?|chromebooks?)\b", text, re.I)
            found_out = (state.filters != old.filters or query.filters or use or concepts or opinion or codes or state.ignore_price
                         != old.ignore_price or state.taka != old.taka)
            if not about_laptops and not found_out:  # 'cheap flights to Bangkok'
                return Reply("message", f"I don't know what “{unused[:80]}” has to do with a "
                    f"laptop, so I "
                             f"didn't search. {ONLY}", old, suggestions=self._follow_ups(old)
                             if old.shown else list(_STARTERS), unread=unused)
            sorry = f"I don't know what to do with “{unused[:80]}”, so I left that out. "
        if not changed:
            if quiet:
                return None
            if re.search(r"\b(?:laptops?|notebooks?" + (r"|computer|buy|kinbo|recommend|suggest|"
                         r"best|help|choose" if old.empty and not unused else "") + r")\b", text, re.I) \
                    and not (query.filters or query.preferences or use or concepts or opinion):
                return Reply("message", "Happy to help! What will you use it for, and what is your "
                             "budget?", old, suggestions=list(_STARTERS), unread=unused)
            if query.filters or query.preferences or use or concepts or opinion:
                return Reply("message", f"That is already part of your search. "
                    f"{self._summary(old)}",
                             old, suggestions=self._follow_ups(old))
            if re.search(r"\b(?:newer|newest|latest|recent|20[12]\d model)\b", text, re.I):
                return Reply("message", "I don't know which laptops are newer: release dates are not in my "
                             "data. You can name a newer processor or graphics card instead.", old,
                             suggestions=self._follow_ups(old) if old.shown else list(_STARTERS))
            if not unused and len(text.split()) > 4:
                unused = text  # only everyday words, but there may be a wish in it
            hint = " Your current search is unchanged." if not old.empty else ""
            return Reply("message", f"I couldn't find a laptop need in that.{hint} {_HELP}", old,
                         suggestions=self._follow_ups(old) if old.shown else list(_STARTERS),
                         unread=unused)
        if re.search(_SHOP, text, re.I):
            notes.append(_SHOP_ANSWER)
        reply = self._results(state, notes, query.contradictory)
        reply.unread = unused
        reply.text = sorry + reply.text
        if re.search(_GENERAL, text, re.I):
            reply.text = ("I can't answer general questions, so I searched for it instead. "
                          f"{reply.text}")
        return reply

    @staticmethod
    def _keep_names(text: str) -> str:
        """Take out words that name a use, but not product names such as 'TUF Gaming'."""
        for _, pattern in USES:
            text = re.sub(pattern, " ", text, flags=re.I)
        return text

    def _opinion(self, text: str) -> tuple[str, str]:
        """Split what is left into an opinion to search for, and words that mean nothing here."""
        codes = self._model_codes | self._cpu_codes
        words = [w for w in _CHAT_WORDS.sub(" ", text).split() if len(w) > 1
                 and w.lower().strip("-") not in codes and not re.fullmatch(r"[\d.,]+", w)]
        cleaned = " ".join(words)
        known = [w for w in re.findall(r"[a-z]+", cleaned.lower()) if w in self._opinion_words]
        if not set(known) - {"high", "long", "full", "big", "low", "many", "much", "support", "good",
                             "fast", "best", "well", "new", "very", "use", "run"}:
            return "", cleaned
        # One known word in a long sentence is usually chance: 'my sister moved to a new design'.
        if known and len(known) * 4 >= len(words):
            # Only words that reviewers use can find anything. The others are listed as unused.
            kept = [w for w in words if set(re.findall(r"[a-z]+", w.lower())) & set(known)]
            return " ".join(kept), " ".join(w for w in words if w not in kept)
        return "", cleaned

    def _removals(self, text: str, state: ChatState) -> tuple[str, ChatState]:
        def drop(names: tuple[str, ...]) -> None:
            nonlocal state
            kept = tuple(f for f in state.filters if f.field not in names)
            wishes = tuple(p for p in state.preferences if p.field not in names)
            state = replace(state, filters=kept, preferences=wishes,
                            text="" if "text" in names else state.text)
        for words, names in _REMOVE.items():
            pattern = (rf"\b(?:any|remove(?: the)?|forget(?: the| about the)?|drop(?: the)?|ignore"
                       rf"(?: the)?) (?:{words})\b(?: limit| filter)?(?: is (?:fine|ok(?:ay)?))?|"
                       rf"\bno (?:{words}) limit\b|\b(?:{words}) (?:does ?n[o']?t|doesnt) matter\b")
            if re.search(pattern, text, re.I):
                text = re.sub(pattern, " ", text, flags=re.I)
                drop(names)
        # 'Remove OLED' drops that condition. Without one, 'remove HP' means no HP.
        text = re.sub(r"\b(?:exclud(?:e|ing)|leave out|skip)(?: the| all| any)?\b", "no", text, flags=re.I)
        for m in list(re.finditer(r"\b(remove|drop|forget|ignore)(?: about)?(?: the| all)? "
                                  r"([^,.;]+?)(?= (?:and|but|then)\b|[,.;]|$)", text, re.I)):
            if state.use and self._use(m[2])[0] == state.use:  # 'drop the gaming'
                text = text.replace(m[0], " ")
                state = replace(state, use=None)
                continue
            meant = {f.field for f in parse(m[2]).filters}
            if meant and meant & {f.field for f in state.filters if f.op != "not in"}:
                text = text.replace(m[0], " ")
                drop(tuple(meant))
            elif meant and m[1].lower() in ("remove", "drop"):
                text = text.replace(m[0], f"no {m[2]}")
        # 'Forget the quiet part'
        if m := re.search(r"\b(?:forget|remove|drop|ignore|never ?mind)(?: about)?(?: the)? (\w+)"
                          r"(?: part| thing)?\b", text, re.I):
            kept = [p for p in state.text.split(", ") if m[1].lower() not in p.lower()]
            if ", ".join(kept) != state.text:
                state = replace(state, text=", ".join(kept))
                text = text.replace(m[0], " ")
        # 'Dell is fine actually' after 'not Dell'
        for item in state.filters:
            if item.field == "brand" and item.op == "not in" and re.search(
                    rf"\b(?:{'|'.join(map(re.escape, item.value))}) (?:is|are|would be) (?:also )?"
                    r"(?:fine|ok(?:ay)?|good|allowed)", text, re.I):
                text = re.sub("|".join(map(re.escape, item.value)), " ", text, flags=re.I)
                state = replace(state, filters=tuple(f for f in state.filters if f is not item))
        return text, state

    def _relative(self, text: str, state: ChatState) -> tuple[str, ChatState]:
        """'cheaper', 'lighter', 'bigger screen', 'more RAM': compared with the first one shown."""
        if not state.shown:
            return text, state
        first = self.row(state.shown[0])
        changes = (
            (r"(?:cheaper|less expensive|lower price|too expensive|too costly|a+ro kom(?: dam\w*)?|kom dam\w*)",
             "price_usd", "<=",
             lambda v: max(50, round(v * 0.8 / 10) * 10), "Price up to ${:,.0f}"),
            (r"(?:lighter|less heavy|too heavy)", "weight_kg", "<=",
             lambda v: round(v - 0.2, 1), "Weight up to {:g} kg"),
            (r"(?:bigger|larger)(?: (?:screen|display|one))?", "screen_inches", ">=",
             lambda v: round(v + 0.8, 1), "Screen from {:g} inches"),
            (r"(?:smaller|more compact)(?: (?:screen|display|one))?", "screen_inches", "<=",
             lambda v: round(v - 0.8, 1), "Screen up to {:g} inches"),
            (r"more (?:ram|memory)", "ram_gb", ">=", lambda v: v * 2, "RAM at least {:g} GB"),
            (r"(?:more|bigger|larger) (?:storage|ssd)", "storage_gb", ">=", lambda v: v * 2,
             "Storage at least {:,.0f} GB"),
        )
        for pattern, name, op, change, label in reversed(changes):
            if re.search(rf"\b{pattern}\b(?! than)", text, re.I) and first.get(name):
                text = re.sub(rf"\b{pattern}\b", " ", text, flags=re.I)
                value = change(first[name])
                item = Filter(name, op, value, label.format(value), "compared with the first one")
                kept = tuple(f for f in state.filters if f.field != name)
                state = replace(state, filters=(*kept, item), by_price=False)
        return text, state

    @staticmethod
    def _merge(state: ChatState, query: ParsedQuery) -> ChatState:
        fields = {f.field for f in query.filters}
        related = {name for group in _RELATED if fields & group for name in group - fields}
        kept = []
        for old in state.filters:
            new = [f for f in query.filters if f.field == old.field]
            if old.field in related and not all(
                    f.op.startswith("not") for f in query.filters if f.field in fields):
                continue
            if not new:
                kept.append(old)
            elif old.op in ("<=", ">=") and {f.op for f in new} in ({"<="}, {">="}) \
                    and old.op != new[0].op:
                limits = {old.op: old.value, new[0].op: new[0].value}
                if limits[">="] <= limits["<="] and old.field != "screen_inches":
                    kept.append(old)  # 'at least $500' after 'under $1000'
            elif old.op == "not in" and new[0].op == "not in":
                kept.append(old)
        wishes = {p.name: p for p in (*state.preferences, *query.preferences)
                  if p.field not in {f.field for f in query.filters}}
        return replace(state, filters=tuple(dict.fromkeys((*kept, *query.filters))),
                       preferences=tuple(wishes.values()), taka=state.taka or query.taka)

    # ---- answering -----------------------------------------------------------------------------

    def _welcome(self, state: ChatState) -> Reply:
        return Reply("message", f"Hi! I can help you choose from {self.count:,} laptops. {_HELP}", state,
                     suggestions=list(_STARTERS))

    def _results(self, state: ChatState, notes: list[str], contradictory: bool = False,
                 more: bool = False) -> Reply:
        use = state.use or "general"
        query = ParsedQuery("", filters=list(state.filters), preferences=list(state.preferences),
                            text=state.text, contradictory=contradictory)
        # With nothing but a use, every laptop is a candidate.
        found = self._engine.search(
            query, limit=SHOWN, by_price=state.by_price, allow_empty=True,
            prefer=lambda ids: self._recommender.ranking(use, ids, state.ignore_price),
            skip_families=state.seen if more else (),
            # Labels match many laptops equally well, so the fit has to decide more often.
            fit_weight=3 if state.ignore_price else 2 if self.labels_only else 1,
            unsuited=lambda ids: self._recommender.unsuited(use, ids))
        if more and not found.hits:
            return Reply("message", "That was the last one that fits. Removing a condition would "
                         "show more.", state, suggestions=["Compare the first two"])
        hits = found.hits or found.nearest
        families = tuple(dict.fromkeys((*(state.seen if more else ()), *(h.family for h in hits))))
        state = replace(state, shown=tuple(h.id for h in hits), seen=families[-200:], focus=None)
        if found.reviewed == 0:  # said in the answer itself
            found.notes = [n for n in found.notes if "have a review" not in n]
        cards = [self.card(h.id, state, h.praise, h.similar_models,
                           h.misses.label if h.misses else "") for h in hits]
        notes = [*notes, *found.notes]
        # A handful among thousands is not worth a sentence.
        if found.unknown * 20 > found.total:
            notes.append(f"{found.unknown:,} more laptops might fit, but a spec you asked about is "
                         "not known for them, so they were left out.")
        text = self._result_text(state, found, cards, contradictory, more)
        return Reply("results", text, state, cards, list(dict.fromkeys(notes)),
                     self._follow_ups(state) if found.hits else self._ways_out(state, found),
                     found.trace)

    def _result_text(self, state: ChatState, found: SearchResult, cards: list[dict[str, Any]],
                     contradictory: bool, more: bool) -> str:
        purpose = f" for {cards[0]['fit']['label']}" if cards and state.use else ""
        if contradictory:
            return "Those conditions contradict each other, so nothing can match. " \
                   "Remove one of them and I'll look again."
        if not found.hits:
            blockers = [f"“{r.dropped.label}” (then {r.count:,} fit)" for r in found.relaxations[:3]]
            text = "No laptop in my data meets all of that."
            if blockers:
                text += f" You could drop {_join(blockers, 'or')}."
            return text + (" These come closest:" if cards else "")
        if more:
            return "Here are the next ones that fit:" if len(cards) > 1 else "One more that fits:"
        top = cards[0]
        if found.total == 1:
            opening = "Only one laptop meets your conditions."
        elif state.filters:
            opening = f"{found.total:,} laptops meet your conditions."
        else:
            opening = f"I looked at all {found.total:,} laptops."
        if state.by_price:
            return f"{opening} The cheapest is the **{top['model']}** at {top['price']}."
        reasons = _join(top["reasons"][:3])
        why = f" It has {reasons}." if reasons else ""
        text = f"{opening} My first pick{purpose} is the **{top['model']}** at " \
               f"{top['price'] or 'an unknown price'}.{why}"
        if top["praise"]:
            text += f" Its review liked: {top['praise'][0]}." if self.labels_only else \
                    f" Its review mentions “{top['praise'][0]}”."
        if state.text and found.reviewed == 0:
            text += f" None of these has a review in my data, so I could not check “{state.text}”."
        elif state.text and found.reviewed is not None and found.reviewed < SHOWN:
            text += f" Only {found.reviewed} of them has a review, so I can only judge " \
                    f"“{state.text}” for that." if found.reviewed == 1 else \
                    f" Only {found.reviewed} of them have a review, so I can only judge " \
                    f"“{state.text}” for those."
        main, points = next(iter(top["fit"]["parts"].items()))
        if state.use and main != "low price" and (points or 0) < WEAK_PART:
            known = f"only {points}/100 for {main}" if points is not None else f"unknown {main}"
            text += f" But it is a weak choice{purpose}: {known}."
            if any(f.field == "price_usd" and f.op == "<=" for f in state.filters):
                text += " A higher budget would help."
        if top["low_price"]:
            text += " Check that price: it is unusually low for these specs."
        if len(cards) > 1 and cards[1]["price_usd"] and top["price_usd"]:
            cheaper = min((c for c in cards[1:] if c["price_usd"]), key=lambda c: c["price_usd"])
            if cheaper["price_usd"] < 0.85 * top["price_usd"]:
                text += f" The **{cheaper['model']}** is a cheaper option at {cheaper['price']}."
        return text

    @staticmethod
    def _answer(asked: str, card: dict[str, Any]) -> str:
        """The spec that was asked about, first."""
        for pattern, name, sentence, label in _ASKED:
            if re.search(pattern, asked):
                value = card[name]
                if value is None or value == "":
                    return f"Its {label} is not in my data. "
                if name == "touchscreen":
                    value = "yes" if value else "no"
                return sentence.format(value) + " "
        return ""

    def _details(self, laptop: int, state: ChatState, asked: str = "") -> Reply:
        card = self.card(laptop, state)
        fit = card["fit"]
        known = [(name, points) for name, points in fit["parts"].items() if points is not None]
        strong = [f"{n} ({p}/100)" for n, p in sorted(known, key=lambda x: -x[1]) if p >= 60][:3]
        weak = [f"{n} ({p}/100)" for n, p in sorted(known, key=lambda x: x[1]) if p < 40][:2]
        answer = self._answer(asked, card)
        if is_question(asked) and not self._use(asked)[0]:
            review = card["pros"], card["cons"], card["has_own_review"]
            quote = not self.labels_only
            if not answer:
                listed = from_listing(asked, card["listed"])
                said = from_review(asked, *review, strict=bool(listed), quote=quote)
                if listed and said.startswith("I don't"):
                    said = "I don't know how good that is: no review in my data mentions it. " \
                        if re.search(r"good|bad|quality|how (?:is|are)|loud|clear|nice", asked) else ""
                answer = listed + said
            elif re.search(r"screen|display", asked) and re.search(
                    r"colou?r|accura|bright|sharp|good|quality|nice|outdoor|sun", asked):
                answer = from_review(asked, *review, quote=quote)  # the size does not answer that
            elif re.search(r"battery|screen|display", asked):  # what reviewers said about it, if anything
                said = from_review(asked, *review, strict=True, quote=quote)
                answer += "" if said.startswith("I don't") else said
        text = answer + f"**{card['model']}** scores {fit['score']} out of 100 for {fit['label']}."
        if strong:
            text += f" Its strongest points are {_join(strong)}."
        if weak:
            text += f" It is weaker on {_join(weak)}."
        if card["pros"]:
            text += f" Reviewers liked: {'; '.join(card['pros'][:4])}."
        if card["cons"]:
            text += f" They complained about: {'; '.join(card['cons'][:4])}."
        if not card["has_own_review"]:
            text += " It has no review in my data, so I can't say how loud, comfortable or " \
                    "long-lasting it is."
        return Reply("details", text, replace(state, focus=laptop), [card],
                     suggestions=self._follow_ups(state, "details"))

    def _compare(self, ids: list[int], state: ChatState) -> Reply:
        cards = [self.card(i, state) for i in ids[:4]]
        if len(cards) < 2:
            return Reply("message", "I need at least two laptops in the list to compare.", state)
        best = max(cards, key=lambda c: c["fit"]["score"])
        text = f"For {best['fit']['label']}, the **{best['model']}** fits best on paper " \
               f"({best['fit']['score']}/100)."
        others = [c["fit"]["score"] for c in cards if c is not best]
        gap = best["fit"]["score"] - max(others)
        if gap <= 3:
            place = "just ahead" if gap else "listed first"
            text = f"These are very close for {best['fit']['label']}. The **{best['model']}** is " \
                   f"{place} ({best['fit']['score']}/100 against {max(others)}/100)."
        for key, word, pick in (("price_usd", "cheapest", min), ("weight_kg", "lightest", min)):
            known = [c for c in cards if c[key]]
            if len(known) == len(cards) and len({c[key] for c in known}) > 1:
                one = pick(known, key=lambda c: c[key])
                value = one["price"] if key == "price_usd" else f"{one['weight_kg']:.3g} kg"
                text += f" The {word} is the **{one['model']}** at {value}."
        return Reply("comparison", text, state, cards,
                     suggestions=self._follow_ups(state, "comparison"))

    def _follow_ups(self, state: ChatState, after: str = "") -> list[str]:
        if not state.shown:
            return list(_STARTERS)
        first = self.row(state.shown[0])
        options = ["Compare the first two"] if len(state.shown) > 1 else []
        if state.text:
            options.append("Ignore reviews")
        options.append("Why the first one?")
        if first["price_usd"] and first["price_usd"] > 250 and not state.by_price:
            options.append("Cheaper")
        if first["weight_kg"] and first["weight_kg"] > 1.4:
            options.append("Lighter")
        if not state.ignore_price:
            options.append("More powerful")
        done = {"comparison": "Compare the first two", "details": "Why the first one?"}.get(after)
        return [o for o in (*options, "Show more") if o != done][:5]

    @staticmethod
    def _ways_out(state: ChatState, found: SearchResult) -> list[str]:
        words = ("brand", "price", "RAM", "storage", "weight", "screen", "graphics", "processor",
                 "system", "reviews")
        names = {name: word for word, fields in zip(words, _REMOVE.values(), strict=True)
                 for name in fields}
        blocked = [names[r.dropped.field] for r in found.relaxations if r.dropped.field in names]
        return [*(f"Any {name}" for name in dict.fromkeys(blocked)), "Start over"][:4]

    # ---- facts ---------------------------------------------------------------------------------

    @property
    def recommender(self) -> Recommender:
        return self._recommender

    def row(self, laptop: int) -> dict[str, Any]:
        cursor = self._con.execute("SELECT * FROM laptops WHERE id = ?", [laptop])
        row = cursor.fetchone()
        if row is None:
            raise KeyError(laptop)
        return dict(zip([c[0] for c in cursor.description], row, strict=True))

    def card(self, laptop: int, state: ChatState | None = None, praise: tuple[str, ...] = (),
             similar: int = 0, misses: str = "") -> dict[str, Any]:
        """Everything the page shows about one laptop. Copied from the database, never generated."""
        state = state or ChatState()
        row = self.row(laptop)
        fit = self._recommender.fit(laptop, state.use or "general", state.ignore_price)
        review = self._con.execute(
            "SELECT pros, cons FROM reviews WHERE id = ?", [laptop]).fetchone() or ("", "")
        pros, cons = ([p.strip() for p in (part or "").split("|") if p.strip()] for part in review)
        keep = ("id", "brand", "model", "price_usd", "cpu_name", "gpu", "gpu_type", "ram_gb",
                "storage_gb", "screen_inches", "resolution_width", "resolution_height",
                "refresh_hz", "panel_type", "touchscreen", "battery_wh", "weight_kg", "os",
                "source")
        price = ""
        if row["price_usd"]:
            price = f"${row['price_usd']:,.0f}"
            if state.taka:
                price += f" (about ৳{round(row['price_usd'] * BDT_PER_USD, -2):,.0f})"
        return {
            **{name: row[name] for name in keep}, "price": price,
            "listed": {name: row[name] or "" for name in ("connectivity", "camera", "extras")},
            "low_price": laptop in self._low, "has_own_review": bool(row["has_own_review"]),
            "fit": asdict(fit), "reasons": self._reasons(row, fit.parts), "praise": list(praise),
            "pros": pros, "cons": cons, "labels_only": self.labels_only, "similar_models": similar, "misses": misses,
        }

    @staticmethod
    def _reasons(row: dict[str, Any], parts: dict[str, int | None]) -> list[str]:
        """The stated specs behind the parts that matter most for the use."""
        storage = row["storage_gb"] or 0
        size = f"{storage / 1024:.3g} TB" if storage >= 1000 else f"{storage:.0f} GB"
        facts = {
            "graphics": f"{row['gpu']} graphics", "processor": f"an {row['cpu_name']} processor"
            if str(row["cpu_name"])[:1] in "AI" else f"a {row['cpu_name']} processor",
            "memory": f"{row['ram_gb'] or 0:g} GB of RAM", "storage": f"{size} of storage",
            "lightness": f"a light {row['weight_kg'] or 0:.3g} kg body",
            "display": "a sharp display" if not row["panel_type"] else
            f"a sharp {row['panel_type']} display",
        }
        return [facts[name] for name, points in parts.items()
                if name in facts and points is not None and points >= 50]


