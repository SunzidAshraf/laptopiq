"""Read a plain-English request with fixed rules, so every filter can be shown and edited.

'gaming laptop under $1200 with 16GB RAM and quiet fans' becomes two filters, and the rest
('gaming quiet fans') is left for text search. No language model is involved.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from laptopiq.search.concepts import extract
from laptopiq.search.filters import Filter
from laptopiq.tiers import at_least_as_fast

# A round figure chosen for this project, not a live or sourced rate. Always shown to the user.
BDT_PER_USD = 122.0
MAX_USD = 11_000  # dearest laptop in the catalogue; a bigger budget without a currency is taka

BRANDS = (
    "Asus", "Lenovo", "HP", "Dell", "Acer", "MSI", "Apple", "Microsoft", "Samsung", "Schenker",
    "Gigabyte", "Razer", "LG", "Infinix", "Huawei", "Alienware", "Avita", "Honor", "Fujitsu",
    "Aorus", "Medion", "Xiaomi", "Chuwi", "Dynabook", "VAIO", "Framework", "Toshiba", "Panasonic",
)
LINES = (  # product lines that are safe to recognise as names
    "macbook air", "macbook pro", "macbook", "thinkpad", "thinkbook", "ideapad", "legion", "yoga",
    "zenbook", "vivobook", "expertbook", "zephyrus", "rog", "tuf", "omen", "victus", "pavilion",
    "envy", "spectre", "elitebook", "probook", "zbook", "omnibook", "xps", "inspiron", "latitude",
    "vostro", "predator", "nitro", "swift", "aspire", "travelmate", "galaxy book",
    "surface laptop", "surface pro", "surface book", "matebook", "stealth", "katana", "loq",
)
_NUM = r"(\d+(?:[.,]\d+)*)"
_AT_MOST = (r"(?:under|below|less than|lower than|lighter than|smaller than|cheaper than|within|"
            r"up to|upto|at most|no more than|not more than|maximum(?: of)?|max\.?|<=?)")
_AT_LEAST = (r"(?:at least|more than|over|above|minimum(?: of)?|min\.?|from|greater than|"
             r"bigger than|larger than|no less than|not less than|>=?)")
_OR_MORE = r"(?:\s*(?:\+|(?:or|and) (?:more|higher|above|better|larger|bigger|newer|later|up(?! to\b))))"
_NOT = (r"(?:not|no|without|except(?: for)?|excluding|avoid|never|other than|hate|dislike|"
        r"(?:any(?:thing|one)?|every(?:thing)?|all|nothing) (?:but|except)|"
        r"(?:do ?n[o']?t|do not)(?: really)? (?:want|like|trust|buy|show(?: me)?)|instead of)")
_FROM = r"(?:(?:an?|any|the|from|by|made by) )*"  # 'not from HP', 'anything but a Dell'
_WITHIN = r"(?:\s*-?\s*(?:er\s+)?(?:moddhe|modhe|modhye|vitore?|bhitore?|tak)\b)"  # Bangla: within
_USD = r"(?:usd|us dollars?|dollars?|bucks)"
_BDT = r"(?:bdt|taka|tk\.?|৳)"


@dataclass(frozen=True)
class Preference:
    """A wish without a number. It moves laptops up, it never removes one."""

    name: str
    field: str
    op: str
    value: float
    source: str = ""


@dataclass
class ParsedQuery:
    raw: str
    filters: list[Filter] = field(default_factory=list)
    preferences: list[Preference] = field(default_factory=list)
    text: str = ""  # what the rules did not use; searched by keyword and meaning
    notes: list[str] = field(default_factory=list)  # assumptions the user should see
    taka: bool = False  # the budget was given in taka
    contradictory: bool = False  # for example over $2000 and under $1000
    concepts: list[str] = field(default_factory=list)  # everyday phrases, in reviewers' words


# Same limits as the traits in data/describe.py. $500 is about the cheapest quarter.
_PREFERENCES = (
    (r"(?:very |super |ultra[- ]?)?(?:light(?:weight)?|portable)(?! (?:gam(?:ing|es?)|use|work|editing))",
     "light", "weight_kg", "<=", 1.4),
    (r"(?:cheap(?:est)?|affordable|low[- ]cost|kom dam\w*|sh?osta|(?:im |i'm )?broke|budget[- ]friendly|budget(?= (?:laptop|notebook|gaming)))",
     "affordable", "price_usd", "<=", 500),
    (r"\blightest\b|not (?:too |very |so |that )?(?:heavy|bulky)", "light", "weight_kg", "<=", 1.4),
    (r"not (?:too |very |so |that )?(?:expensive|costly|pricey)|cheaper",
     "affordable", "price_usd", "<=", 500),
    (r"(?:small|compact)(?: (?:screen|laptop|size))?", "compact", "screen_inches", "<=", 13.6),
    (r"(?:big|large|bigger|larger|biggest|largest)(?: (?:screen|display))", "large screen", "screen_inches", ">=", 17),
    (r"high refresh(?:[- ]rate)?", "high refresh rate", "refresh_hz", ">=", 120),
    (r"high[- ]res(?:olution)?", "high resolution", "resolution_height", ">=", 1400),
)
# Words that carry no search meaning once the filters are taken out.
_FILLER = re.compile(
    r"\b(?:a|an|the|i|i'm|im|me|my|we|you|please|want|wants|need|needs|looking|look|for|find|show|"
    r"give|get|buy|some|any|with|and|or|but|that|which|has|have|having|is|are|am|be|to|of|in|on|"
    r"at|it|its|laptops?|notebooks?|computers?|pc|best|good|great|nice|budget|price|priced|cost|"
    r"costs|costing|around|under|can|will|would|should|like|something|one|recommend|suggest|new|"
    r"also|very|really|than|about|my|from|by|as|so|do|does|use|using|don'?t|too|model|models)\b", re.I)


def _number(text: str) -> float:
    if re.fullmatch(r"\d{1,3}(,\d{2,3})+(\.\d+)?", text):  # 1,200 and the South Asian 1,20,000
        text = text.replace(",", "")
    return float(text.replace(",", "."))


class _Reader:
    """Matches patterns one after another and blanks what was used, so nothing counts twice."""

    def __init__(self, raw: str) -> None:
        self.result = ParsedQuery(raw)
        text = raw.replace("’", "'").replace("–", "-").replace("″", '"').replace("”", '"')
        self.rest = re.sub(r"\s+", " ", text).strip()

    def each(self, pattern: str, use: Callable[[re.Match[str]], bool | None]) -> None:
        """Call `use` for every match. Returning False leaves the text for later rules."""
        def handle(match: re.Match[str]) -> str:
            return match[0] if use(match) is False else " ; "
        self.rest = re.sub(pattern, handle, self.rest, flags=re.I)

    def add(self, name: str, op: str, value: object, label: str, match: re.Match[str]) -> None:
        item = Filter(name, op, value, label, match[0].strip())
        if all((f.field, f.op, f.value) != (name, op, value) for f in self.result.filters):
            self.result.filters.append(item)

    def note(self, text: str) -> None:
        if text not in self.result.notes:
            self.result.notes.append(text)


def _bound(low: str | None, high: str | None, more: str | None, default: str) -> str:
    if high:
        return "<="
    if low or more:
        return ">="
    return default


def _prices(r: _Reader) -> None:
    def money(number: str, unit: str | None, currency: str, start: bool = False) -> float:
        value = _number(number)
        unit = (unit or "").lower()
        value *= 1000 if unit in ("k", "thousand", "hajar", "hazar") else 100_000 if unit.startswith("la") else 1
        taka = bool(re.search(_BDT, currency, re.I)) or unit.startswith(("la", "ha"))
        guessed = not taka and not re.search(rf"\$|{_USD}", currency, re.I) and value > MAX_USD
        if taka or guessed:
            r.result.taka = True
            why = " because the number is too high for dollars" if guessed else ""
            r.note(f"Read as taka{why}. Converted at an assumed {BDT_PER_USD:g} taka per dollar, "
                   "not a live rate.")
            # Whole dollars, as shown: a laptop at $820 must fit a limit that is shown as $820.
            return round(value / BDT_PER_USD)
        return round(value, 2)

    amount = rf"{_NUM}\s*(k|lakhs?|lacs?|ha[jz]ar|thousand)?\b"
    money_sign = rf"(?:\$|{_BDT})"
    after = rf"(?:\s*(?:{_USD}|{_BDT}|\$))"
    not_unit = (r"(?!\s*(?:-\s*)?(?:gb|tb|hz|kg|kgs|g\b|lbs?|pounds?|inch|inches|in\b|\"|wh|nits|"
                r"hours?|hrs?|mm|cm|p\b|cores?|%|\d|\.\d))")

    def between(m: re.Match[str]) -> bool | None:
        if not re.search(rf"\$|{_USD}|{_BDT}|budget|price", m[0], re.I) and _number(m[3]) < 200 and not m[4]:
            return False
        low = money(m[1], m[2] or (m[4] if _number(m[1]) < _number(m[3]) * 10 else None), m[0])
        high = money(m[3], m[4], m[0])
        if low > high:
            low, high = high, low
        r.add("price_usd", ">=", low, f"Price from ${low:,.0f}", m)
        r.add("price_usd", "<=", high, f"Price up to ${high:,.0f}", m)
        return None

    def around(m: re.Match[str]) -> bool | None:
        value = money(m[1], m[2], m[0])
        if value < 100:
            return False
        low, high = round(value * 0.85, 2), round(value * 1.15, 2)
        r.add("price_usd", ">=", low, f"Price from ${low:,.0f}", m)
        r.add("price_usd", "<=", high, f"Price up to ${high:,.0f}", m)
        r.note("'Around' a price means 15% below to 15% above.")
        return None

    def limit(m: re.Match[str]) -> bool | None:
        value = money(m["n"], m["k"], m[0])
        clear = re.search(rf"\$|{_USD}|{_BDT}|budget|price|cost|cheaper", m[0], re.I) or m["k"]
        if value < (20 if clear else 100):
            return False
        op = ">=" if m["low"] else "<="
        r.add("price_usd", op, value, f"Price {'from' if op == '>=' else 'up to'} ${value:,.0f}", m)
        return None

    r.each(rf"\b(?:between |from |price |budget )?{money_sign}?\s*{amount}{after}?\s*(?:-|to|and)\s*"
           rf"{money_sign}?\s*{amount}{not_unit}{after}?", between)
    r.each(rf"(?:\b(?:around|about|roughly|approximately|near|nearly)|~)\s*{money_sign}?\s*{amount}"
           rf"{not_unit}{after}?", around)
    words = r"(?:\b(?:budget|price|cost|costs|costing)\b(?: is| of| limit)?:?\s*)"
    trailing = rf"(?:\s*(?:budget|max(?:imum)?|or (?:less|under|below))|{_WITHIN})?"
    number = rf"{money_sign}?\s*(?P<n>\d+(?:[.,]\d+)*)\s*(?P<k>k|lakhs?|lacs?|ha[jz]ar|thousand)?\b{not_unit}"
    r.each(rf"{words}?(?:(?P<low>{_AT_LEAST})|(?P<high>{_AT_MOST}))\s*{number}{after}?"
           rf"{trailing}", limit)
    r.each(rf"{words}(?P<low>)(?P<high>){number}{after}?{trailing}", limit)
    r.each(rf"(?P<low>)(?P<high>)(?:{money_sign}\s*(?P<n>\d+(?:[.,]\d+)*)\s*(?P<k>k|lakhs?|lacs?|ha[jz]ar|thousand)?\b"
           rf"{not_unit}){trailing}", limit)
    r.each(rf"(?P<low>)(?P<high>)\b(?P<n>\d+(?:[.,]\d+)*)\s*(?P<k>k|lakhs?|lacs?|ha[jz]ar|thousand)?{after}"
           rf"{trailing}", limit)
    # '1.5k max'
    r.each(rf"(?P<low>)(?P<high>)\b{number}(?:\s*(?:max(?:imum)?|budget|or (?:less|under|below))\b|{_WITHIN})",
           limit)
    # '80k' or '50 hajar' alone; '4k' and '2k' are screens
    r.each(r"(?P<low>)(?P<high>)\b(?P<n>\d{2,3}|\d+(?:\.\d+)?(?=\s*(?:la|ha)))\s*(?P<k>k|lakhs?|lacs?|ha[jz]ar)\b",
           limit)
    # '4060 laptop for 1000'
    r.each(r"(?<![\d.,$])\b(?P<num>[2-5]0[5-9]0)(?P<ti>\s*ti)?\b(?=\s*(?:laptop|gpu|graphics|gaming))",
           lambda m: r.add("gpu", "contains", (f"RTX {m['num']}{' Ti' if m['ti'] else ''}",),
                           f"Graphics: RTX {m['num']}{' Ti' if m['ti'] else ''}", m))
    r.each(rf"\bfor (?P<low>)(?P<high>)(?!20[12]\d\b){number}{trailing}", limit)


def _sizes(r: _Reader) -> None:
    prefix = rf"(?:(?P<low>{_AT_LEAST})\s*|(?P<high>{_AT_MOST})\s*)?(?P<exact>exactly\s*)?"

    def spec(name: str, label: str, unit: str, scale: Callable[[re.Match[str]], float] | None = None
             ) -> Callable[[re.Match[str]], None]:
        def use(m: re.Match[str]) -> None:
            value = scale(m) if scale else _number(m["n"])
            op = "=" if m["exact"] else _bound(m["low"], m["high"], None, ">=")
            words = {"<=": "up to", ">=": "at least", "=": "exactly"}[op]
            shown = f"{value / 1000:g} TB" if unit == "GB" and value >= 1000 else f"{value:g} {unit}"
            r.add(name, op, value, f"{label} {words} {shown}", m)
        return use

    def generation(m: re.Match[str]) -> None:
        op, words = (">=", " or newer") if m["more"] else ("=", "")
        r.add("intel_generation", op, float(m["n"]), f"Intel generation: {m['n']}{words}", m)
    r.each(rf"\b(?:intel\s*)?(?P<n>[4-9]|1\d)th[- ]?gen(?:eration)?\b(?P<more>{_OR_MORE})?(?:\s*intel)?",
           generation)
    gb = r"\b(?P<n>\d+(?:\.\d+)?)\s*(?:gb|gigs?|g)\b" + _OR_MORE + "?"
    r.each(rf"{prefix}{gb}(?: of)?\s*(?:vram|video (?:memory|ram)|graphics(?: memory| cards?)?|gpu)",
           spec("gpu_vram_gb", "Video memory", "GB"))
    r.each(rf"{prefix}{gb}(?: of)?\s*(?:(?:ddr\d\w*|lpddr\d\w*|unified)\s*)?(?:ram|memory)\b"
           + _OR_MORE + "?", spec("ram_gb", "RAM", "GB"))
    r.each(rf"\bram\s*(?:of\s*)?{prefix}{gb}", spec("ram_gb", "RAM", "GB"))
    drive = r"(?:\s*(?:of\s*)?(?:nvme|pcie|ssd|hdd|storage|disk(?: space)?|hard (?:drive|disk)|drive))"
    r.each(rf"{prefix}\b(?P<n>\d+(?:\.\d+)?)\s*tb\b{_OR_MORE}?{drive}*",
           spec("storage_gb", "Storage", "GB", lambda m: _number(m["n"]) * 1000))  # some list 1 TB as 1000 GB, some as 1024
    r.each(rf"{prefix}{gb}{drive}+", spec("storage_gb", "Storage", "GB"))

    r.each(r"(?P<exact>)(?P<low>)(?P<high>)\b(?P<n>128|256|512|1000|1024)\s*(?:ssd|nvme|storage)\b",
           spec("storage_gb", "Storage", "GB"))

    def pair(m: re.Match[str]) -> None:
        storage = _number(m[2]) * (1000 if m[3] and m[3].lower() == "tb" or _number(m[2]) < 5 else 1)
        r.add("ram_gb", ">=", _number(m[1]), f"RAM at least {m[1]} GB", m)
        shown = f"{storage / 1000:g} TB" if storage >= 1000 else f"{storage:g} GB"
        r.add("storage_gb", ">=", storage, f"Storage at least {shown}", m)
    r.each(r"\b(4|8|12|16|24|32|64)\s*(?:gb)?\s*/\s*(128|256|512|1000|1024|[12](?=\s*tb))\s*(gb|tb)?\b", pair)

    def bare_gb(m: re.Match[str]) -> None:
        # '16/512' shorthand and a lone '16GB': small sizes are RAM, large ones are storage.
        value = _number(m["n"])
        name, label = ("ram_gb", "RAM") if value <= 96 else ("storage_gb", "Storage")
        r.add(name, ">=", value, f"{label} at least {value:g} GB", m)
        r.note(f"'{m[0].strip()}' was read as {label}.")
    r.each(gb, bare_gb)

    r.each(rf"{prefix}\b(?P<n>\d+(?:\.\d+)?)\s*hz\b{_OR_MORE}?(?:\s*(?:refresh rate|display|screen))?",
           spec("refresh_hz", "Refresh rate", "Hz"))
    r.each(rf"(?:battery\s*(?:of\s*)?)?{prefix}\b(?P<n>\d+(?:\.\d+)?)\s*wh\b{_OR_MORE}?(?:\s*battery)?",
           spec("battery_wh", "Battery", "Wh"))
    r.each(rf"{prefix}\b(?P<n>\d+)\s*nits?\b{_OR_MORE}?(?:\s*(?:display|screen|brightness))?",
           spec("brightness_nits", "Brightness", "nits"))

    def weight(m: re.Match[str]) -> None:
        value = _number(m["n"]) * (0.4536 if m["u"].lower().startswith(("lb", "pound")) else 1)
        op = _bound(m["low"], m["high"], None, "<=")
        value = round(value, 2)
        r.add("weight_kg", op, value,
              f"Weight {'at least' if op == '>=' else 'up to'} {value:g} kg", m)
    r.each(rf"(?:weigh(?:s|ing|t)?\s*)?{prefix}\b(?P<n>\d+(?:[.,]\d+)?)\s*(?P<u>kgs?|kilos?|lbs?|pounds?)\b",
           weight)

    inch = r"(?:\s*-?\s*(?:inch(?:es)?|in\b(?! )|\"))"
    screen = r"(?:\s*(?:screen|display))?"

    def size_range(m: re.Match[str]) -> None:
        low, high = sorted((float(m[1]), float(m[2])))
        r.add("screen_inches", ">=", round(low - 0.3, 1), f"Screen from {low:g} inches", m)
        high_limit = round(high + (0.7 if high == int(high) else 0.1), 1)
        r.add("screen_inches", "<=", high_limit, f"Screen up to {high:g} inches", m)
    r.each(rf"\b(\d{{2}}(?:\.\d)?){inch}?\s*(?:-|to|and|or)\s*(\d{{2}}(?:\.\d)?){inch}{screen}",
           size_range)

    def size(m: re.Match[str]) -> None:
        value = float(m["n"])
        op = _bound(m["low"], m["high"], m["more"], "=")
        if op == "=":  # shops call 15.6 a '15 inch' and 13.3 a '13 inch' laptop
            whole = value == int(value)
            low, high = (value - 0.3, value + 0.7) if whole else (value - 0.1, value + 0.1)
            r.add("screen_inches", ">=", round(low, 1), f"Screen from {low:.1f} inches", m)
            r.add("screen_inches", "<=", round(high, 1), f"Screen up to {high:.1f} inches", m)
        else:
            words = "at least" if op == ">=" else "up to"
            if op == "<=" and value == int(value) and not re.search(r"than|under|below|<", m["high"] or "", re.I):
                value = round(value + 0.7, 1)  # 'max 15 inch' includes 15.6, 'under 15 inch' does not
            r.add("screen_inches", op, value, f"Screen {words} {value:g} inches", m)
    r.each(rf"{prefix}\b(?P<n>\d{{1,2}}(?:\.\d)?){inch}(?P<more>{_OR_MORE})?{screen}", size)

    for pattern, rows, name in (
        (r"\b(?:4k|uhd(?! (?:graphics|\d{3}))|2160p)\b(?! (?:videos?|footage|edit\w*|clips?|content|render\w*)\b)", 2160, "4K"),
        (r"\b(?:qhd\+?|wqhd|2\.?5k|1440p|2k)(?!\w)", 1440, "QHD"),
        (r"\b(?:full[- ]?hd|fhd\+?|1080p)(?!\w)", 1080, "Full HD"),
    ):
        r.each(rf"{pattern}{_OR_MORE}?{screen}", lambda m, rows=rows, name=name: r.add(
            "resolution_height", ">=", rows, f"Resolution at least {name}", m))


def _names(r: _Reader) -> None:
    def listed(words: str) -> str:
        return rf"(?:{words})(?:\s*(?:,|/|or|and|nor)\s*(?:{words}))*"

    def names(name: str, label: str, words: dict[str, str], contains: bool = False,
              suffix: str = "") -> None:
        """'HP or Dell' allows either. 'not HP or Dell' rules out both."""
        pattern = "|".join(sorted(words, key=len, reverse=True))

        def use(m: re.Match[str]) -> None:
            found: list[str] = []
            for hit in re.finditer(rf"\b(?:{pattern})\b", m["list"], re.I):
                value = next(v for k, v in words.items() if re.fullmatch(k, hit[0], re.I))
                if value not in found:
                    found.append(value)
            negative = bool(m["no"])
            op = {(False, False): "in", (False, True): "not in", (True, False): "contains",
                  (True, True): "not contains"}[contains, negative]
            shown = f"{label}: {'not ' if negative else ''}{' or '.join(found)}"
            r.add(name, op, tuple(found), shown, m)
        r.each(rf"(?:\b(?P<no>{_NOT})\s+{_FROM})?(?P<list>\b{listed(pattern)}\b){suffix}", use)

    def gpu_model(m: re.Match[str]) -> None:
        text = f"{m['kind'].upper()} {m['num']}{' Ti' if m['ti'] else ''}"
        better = m["more"] and not m["no"]
        r.add("gpu", "not contains" if m["no"] else "contains",
              at_least_as_fast(text) if better else (text,),
              f"Graphics: {'not ' if m['no'] else ''}{text}{' or better' if better else ''}", m)
        if better:
            r.note(f"'{text} or better' uses this project's own order of NVIDIA cards, "
                   "not benchmark results.")
    r.each(rf"(?:\b(?P<no>{_NOT})\s+{_FROM})?\b(?:nvidia )?(?:geforce )?(?P<kind>rtx|gtx)\s*"
           rf"(?P<num>\d{{4}})\s*(?P<ti>ti)?\b(?P<more>{_OR_MORE})?(?:\s*(?:gpu|graphics(?: card)?))?",
           gpu_model)
    card = r"(?:gpu|graphics(?: cards?)?|video card)"

    def gpu_type(value: str) -> Callable[[re.Match[str]], None]:
        other = {"dedicated": "integrated", "integrated": "dedicated"}[value]
        def use(m: re.Match[str]) -> None:
            chosen = other if m["no"] else value
            r.add("gpu_type", "in", (chosen,), f"Graphics: {chosen}", m)
        return use
    no = rf"(?:\b(?P<no>{_NOT})\s+{_FROM})?"

    def maker(m: re.Match[str]) -> None:
        name = "NVIDIA" if m["name"].lower() == "nvidia" else m["name"].upper()
        r.add("gpu", "not contains" if m["no"] else "contains", (name,),
              f"Graphics: {'not ' if m['no'] else ''}{name}", m)
    r.each(rf"{no}\b(?P<name>nvidia|rtx|gtx)(?:\s+{card})?\b", maker)
    r.each(rf"{no}\b(?:dedicated|discrete)(?:\s+{card})?\b", gpu_type("dedicated"))
    r.each(rf"{no}\b(?:integrated|onboard)\s+{card}\b", gpu_type("integrated"))

    def tier(m: re.Match[str]) -> None:
        series, start = m["s"], int(m["n"])
        maker = "Core i" if series.lower().endswith("i") else "Ryzen "
        steps = [n for n in (3, 5, 7, 9) if n >= start]
        r.add("cpu_family", "in", tuple(f"{maker}{n}" for n in steps),
              f"Processor: {maker}{start} or higher", m)
        r.note(f"'{maker}{start} or higher' covers the {maker.strip()} series only. A higher number "
               "is not always faster, because generations differ.")
    r.each(rf"\b(?P<s>(?:intel )?(?:core )?i|(?:amd )?ryzen )\s*-?(?P<n>[3579])\b{_OR_MORE}", tier)
    cpus = {rf"(?:intel )?(?:core )?i-?{n}": f"Core i{n}" for n in (3, 5, 7, 9)}
    cpus |= {rf"(?:intel )?(?:core )?ultra {n}": f"Core Ultra {n}" for n in (5, 7, 9)}
    cpus |= {rf"(?:amd )?ryzen {n}": f"Ryzen {n}" for n in (3, 5, 7, 9)}
    cpus |= {rf"(?:apple )?m{n}": f"M{n}" for n in (1, 2, 3, 4, 5)}
    cpus |= {"snapdragon x": "Snapdragon X", "celeron": "Celeron", "pentium": "Pentium"}
    names("cpu_family", "Processor", cpus, suffix=r"(?:\s*(?:cpu|processor|chip))?")
    names("cpu_maker", "Processor maker",
          {"intel": "Intel", "amd": "AMD", "qualcomm|snapdragon": "Qualcomm"},
          suffix=r"(?:\s*(?:cpu|processor|chip))?(?! arc| iris| uhd)")

    def similar(m: re.Match[str]) -> None:
        r.note(f"'{m[0].strip()}' is a comparison, so it was not used as a filter. Finding laptops "
               "similar to another one is not built yet.")
    known = "|".join([*(line.replace(" ", r"\s*") for line in LINES), *map(str.lower, BRANDS)])
    r.each(rf"\b(?:(?:similar to|alternatives? to|(?<!don't )(?<!dont )(?<!not )(?<!really )like) (?:an? |the )?(?:{known})"
           rf"|(?:{known})(?:[- ]like| alternatives?| killer))\b", similar)
    names("model", "Product line", {line.replace(" ", r"\s*") + "s?": line for line in LINES},
          True)
    names("brand", "Brand", {brand.lower(): brand for brand in BRANDS})
    names("os", "System", {
        "windows(?: 1[01])?": "windows", "mac ?os|macs?": "macos", "chrome ?os|chromebooks?":
        "chromeos", "linux|ubuntu": "linux"})
    names("panel_type", "Display", {
        "oled|amoled": "OLED", "mini[- ]?led": "Mini-LED", "ips": "IPS"},
        suffix=r"(?:\s*(?:screen|display|panel))?")

    # Not needing one is not a reason to rule it out.
    r.each(r"\b(?:do ?n[o']?t|do not) (?:need|care about) (?:an? |the )?touch[- ]?screen\b",
           lambda m: None)
    if re.search(r"\b(?:2|two)[- ]in[- ](?:1|one)\b|convertible|foldable", r.rest, re.I):
        r.note("Whether a laptop folds (2-in-1) is not in my data, so I looked for a touchscreen.")
        r.each(r"\b(?:(?:2|two)[- ]in[- ](?:1|one)|convertible|foldable)\b", lambda m: r.add(
            "touchscreen", "=", 1, "Touchscreen: yes", m))

    def touch(m: re.Match[str]) -> None:
        wanted = 0 if m["no"] else 1
        r.add("touchscreen", "=", wanted, f"Touchscreen: {'yes' if wanted else 'no'}", m)
    r.each(rf"{no}\btouch(?:[- ]?screen(?: display)?s?)?\b(?![- ]?(?:pad|bar|id|typ|point))", touch)
    r.each(r"\b(?P<no>non)[- ]touch(?:[- ]?screen)?\b", touch)


def _join_alternatives(result: ParsedQuery) -> None:
    """'RTX 4060 or RTX 4070' and 'Asus TUF vs HP Victus' mean either, never both at once."""
    either = re.search(r"\b(?:or|and|vs\.?|versus)\b|[/,]", result.raw, re.I)
    joined: list[Filter] = []
    for item in result.filters:
        same = next((n for n, f in enumerate(joined) if f.field == item.field and f.op == item.op
                     and item.op in ("in", "contains")), None)
        if same is None or (item.field == "model" and not either):
            joined.append(item)
            continue
        first = joined[same]
        name, _, shown = item.label.partition(": ")
        joined[same] = Filter(
            item.field, item.op, tuple(dict.fromkeys((*first.value, *item.value))),
            f"{first.label} or {shown or name}", f"{first.source}, {item.source}")
    lines = next((f for f in joined if f.field == "model"), None)
    if lines and len(lines.value) > 1:  # 'Dell XPS vs MacBook Pro': the lines say enough
        joined = [f for f in joined if (f.field, f.op) != ("brand", "in")]
    result.filters = joined


NEVER = (r"\b(?:(?:does|do|did|should|must|can|ca|wo|will|would|is|are|could|need)(?: ?n[o']?t| ?not)|"
         r"cannot|dont|cant|wont|never|not)")

# Only these may stand between: 'not MSI and less than $750' is two separate wishes.
SPEND = (r"(?:want|wanna|like|to|be|cost|costs|costing|spend|pay|go|afford|it|i|you|priced|"
         r"really|anything)")


def _simplify(text: str) -> str:
    """Rewrite a few ways of naming an amount, so the price rules can read them."""
    def total(m: re.Match[str]) -> str:
        return f"{float(m[1]) * 100_000 + float(m[2]) * 1000:.0f} taka"
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s*(?:lakhs?|lacs?)\s*(?:and\s*)?(\d+)\s*(?:ha[jz]ar|thousand|k)\b"
                  r"(?:\s*(?:taka|tk|bdt))?", total, text, flags=re.I)
    text = re.sub(r"\b[345]g\b(?! ?(?:b|ram|memory))", "lte", text, flags=re.I)  # mobile internet, not RAM
    text = re.sub(r"(\S*\d\S*) theke (?=\S*\d)", r"\1 to ", text, flags=re.I)  # Bangla: from
    # 'nothing above 1000' is an upper limit, 'nothing under 500' a lower one
    no = r"\b(?:nothing|not|never|no|none|do ?n[o']?t|should ?n[o']?t|can ?n?[o']?t)(?: \w+)?"
    text = re.sub(rf"{NEVER} (?:{SPEND} ){{0,3}}?"
                  r"(?:more|higher|greater) than\s+(?=[$৳\d])", " under ", text, flags=re.I)
    text = re.sub(rf"{NEVER} (?:{SPEND} ){{0,3}}?"
                  r"(?:less|lower|fewer) than\s+(?=[$৳\d])", " at least ", text, flags=re.I)
    text = re.sub(rf"{no} (?:above|over|higher than|exceed(?:ing)?|cross(?:ing)?|beyond)\s+(?=[$৳\d])", " under ",
                  text, flags=re.I)
    text = re.sub(rf"{no} (?:under|below|lower than)\s+(?=[$৳\d])", " at least ", text, flags=re.I)
    text = re.sub(r"\b(\d+(?:\.\d+)?[\s-]*(?:inch(?:es)?|\"|kg|gb|tb))\s*or (?:less|smaller|lighter|under|below|lower)\b",
                  r"max \1", text, flags=re.I)
    text = re.sub(r"\b(\d+(?:\.\d+)?[\s-]*(?:inch(?:es)?|\"|kg))\s*max(?:imum)?\b(?!\s*\d)", r"max \1", text,
                  flags=re.I)
    lines = "|".join(re.escape(line).replace(r"\ ", r"\s*") for line in LINES)  # 'HP Victus 15'
    text = re.sub(rf"\b({lines}) (1[3-8])\b(?!\s*(?:inch|\"|''|[.,]\d|-|gb|tb|hz|k\b|ram|or\b|to\b|th\b))",
                  r"\1 \2 inch", text, flags=re.I)
    # '$500 max 13 inch': the 'max' belongs to the money
    text = re.sub(r"((?:\$|৳)\s?\d(?:[\d,.]*\d)?\s?k?|\b\d(?:[\d,.]*\d)?\s?k?\s?(?:usd|dollars?|taka|tk|bdt))\s+"
                  r"max(?:imum)?\b", r"under \1", text, flags=re.I)
    # '$1000 or more' and '80k taka minimum'
    text = re.sub(r"((?:\$|৳)\s?\d(?:[\d,.]*\d)?\s?k?|\b\d(?:[\d,.]*\d)?\s?k?\s?(?:\$|usd|dollars?|taka|tk|bdt))"
                  r"\s*(?:at least|minimum|min\b|(?:or|and) (?:more|above|higher|over|up(?! to\b))|\+)",
                  r"at least \1", text, flags=re.I)
    text = re.sub(r"\b(1\d(?:\.\d)?)in\b", r"\1 inch", text, flags=re.I)  # '14in'
    text = re.sub(r"\b(ram|memory) (4|8|12|16|24|32|48|64|96|128)\b(?!\s*(?:gb|gigs?|g\b|tb|/))", r"\2gb ram", text,
                  flags=re.I)
    # The 11 of 'Windows 11 and 15 inch' is not a size
    text = re.sub(r"\b(windows|win) ?1[01]\b", "windows", text, flags=re.I)
    # 'my budget is 1200 but can stretch to 1400': the higher one is the limit
    return re.sub(r"\$?\d[\d,.]*k?\b[^\d]{0,30}\b(?:stretch|go|increase|extend)(?: it)?(?: up)? to\b",
                  "up to", text, flags=re.I)


def _check(result: ParsedQuery) -> None:
    if re.search(r"\d+\s*(?:hours?|hrs?)", result.raw, re.I):
        result.notes.append("Battery life in hours is not in the data, only capacity in Wh. "
                            "Reviews that mention battery life are searched instead.")
    for name in {f.field for f in result.filters}:
        low = [f.value for f in result.filters if f.field == name and f.op == ">="]
        high = [f.value for f in result.filters if f.field == name and f.op == "<="]
        if low and high and max(low) > min(high):
            result.contradictory = True
            result.notes.append(
                f"These conditions contradict each other: {name.split('_')[0]} from {max(low):g} "
                f"and up to {min(high):g}.")


def parse(raw: str) -> ParsedQuery:
    reader = _Reader(raw)
    reader.rest = _simplify(reader.rest)
    _sizes(reader)
    _names(reader)
    _prices(reader)
    for pattern, name, column, op, value in _PREFERENCES:
        reader.each(rf"(?<!not )(?<!non-)\b{pattern}\b", lambda m, p=(name, column, op, value): (
            reader.result.preferences.append(Preference(*p, source=m[0].strip()))))
    rest, found = extract(reader.rest)
    text = _FILLER.sub(" ", rest.replace(";", " "))
    text = re.sub(r"[^\w\s'+.-]|(?<!\w)[-'.+]+|[-'.]+(?!\w)", " ", text)
    reader.result.concepts = found
    reader.result.text = re.sub(r"\s+", " ", " ".join((*found, text))).strip()
    _join_alternatives(reader.result)
    _check(reader.result)
    return reader.result
