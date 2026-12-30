"""What the chatbot cannot know, so it can say so instead of showing laptops anyway."""

from __future__ import annotations

import re

ONLY = "I can only help you choose a laptop, using the specs, listed prices and reviews in my data."

_PRODUCTS = (r"(?:smart ?)?phones?|mobiles?|iphones?|ipads?|tablets?|cars?|(?:motor)?bikes?|"
             r"bicycles?|"
             r"monitors?|headphones?|earphones?|earbuds?|headsets?|tvs?|televisions?|printers?|"
             r"smart ?watch(?:es)?|routers?|desktops?|dslrs?|consoles?|playstations?|xbox|fridges?|"
             r"mouse|mice|microwaves?|ovens?|blenders?|sofas?|flights?|tickets?|guitars?|"
             r"power ?banks?|"
             r"cameras? for (?:vlog|photo|travel|youtube)\w*|refrigerators?|washing machines?|"
             r"air conditioners?|houses?|flats?|shoes?|gifts? cards?")
_MEDIA = (r"movies?|films?|songs?|books?|novels?|games?|restaurants?|hotels?|recipes?|"
          r"universit(?:y|ies)|"
          r"colleges?|schools?|jobs?|doctors?|hospitals?|websites?|apps?|places?|courses?")
_BEFORE = (r"(?:(?:hi|hello|hey|please|can|could|would|you|u|i|we|need|want|to|do|sell|have|buy|"
           r"get|find|show|tell|give|me|"
           r"us|my|suggest|recommend|(?:looking|searching) for|a|an|the|any|some|best|good|better|"
           r"cheap|cheapest|new|nice|"
           r"great|gaming|which|what|is|are|top|decent|used|wireless|bluetooth|electric|smart|4k|"
           r"samsung|"
           r"apple|hp|dell|asus|lenovo|msi|acer|lg|sony|xiaomi|huawei|\d+[- ]inch)[\s,]+)*")
_PART = (r"(?!\s*(?:ports?|jacks?|chargers?|cables?|connect\w*|support|slots?|adapters?|laptops?|"
         r"outputs?|"
         r"workstations?|processors?|replacements?|mode|graphics))")
_LAPTOP = (r"\b(?:laptops?|notebooks?|ultrabooks?|macbooks?|chromebooks?|thinkpads?|ideapads?|"
           r"vivobooks?|"
           r"zenbooks?)\b")
_ASKS_FOR_ONE = (r"\b(?:need|want|looking for|searching for|lagbe|chai|suggest|recommend|under|"
                 r"below|budget|"
                 r"should i (?:buy|get|choose)|can i (?:buy|get))\b|"
                 r"\blaptops? (?:for|with|that|to|can)\b|\b(?:good|gaming|\w+est|most|cheap|"
                 r"light)\b.*\blaptops?\b|"
                 r"\bhow many\b.*\b(?:laptops|models)\b(?!.*\bsold\b)")
_START = r"^(?:(?:hey|hi|hello|ok|okay|so|and|but|please|well|btw|now)[\s,]+)*"
_QUESTION = (rf"{_START}(?:who|whose|when|why|how|what|what'?s|which|where|is|are|was|were|do|"
             rf"does|did|"
             r"will|would|can|could|has|have|should)\b|\?\s*$")

# Never about a laptop in the data, also when a brand is named.
_KNOWLEDGE = (rf"{_START}(?:who\b|whose\b|when\b|why (?:is|are|was|do|does|did|can)\b|"
              r"how (?:do|to|does|did|can|come|old|far|many)\b|how long (?:do|does|will|until)\b|"
              r"explain \w|define\b|translate\b|write\b|sing\b|solve\b|calculate\b|"
              r"tell me (?:a|an|something|how|why|who|about the (?:history|story))\b|(?:can|could|"
              r"would) you (?:write|explain|translate|"
              r"teach|tell|sing|solve|fix|cook)\b|do you (?:like|know|think|believe|love|"
              r"have (?:a|any) "
              r"(?:friends?|feelings?|girlfriend|boyfriend|family))\b|which laptops? (?:did|does|"
              r"do) (?!i|you|we)\w+)")
# About the world, unless a laptop or brand is named.
_WORLD = (rf"{_START}(?:what(?:'s|s| is| are| was| were| does| did| happen\w*)|did|does|will|is|"
          r"are|was|were|has|have)\b(?!\s+(?:you|there|not|any)\b)")
# Never about a laptop, whatever is on the page.
_ALWAYS = (r"\bwhat (?:time|day|date|year) is it\b|\bwhat(?:'s| is) the (?:time|date)\b|"
           r"\bweather\b|"
           r"\bis it (?:going to )?(?:rain|snow|cold|sunny)\w*|"
           r"\bshould i (?:learn|study|eat|watch|read|wear|visit|cook|say|write|play|marry|"
           r"invest)\b|"
           r"\bdo my \w+|"
           rf"{_START}(?:open|call|send|remind)\s+\w+|"
           r"\b(?:can|could|will) you (?:please )?(?:call|open|send|order|book|buy|google|remind|"
           r"play)\b")
_TROUBLE = (r"\bmy (?:\w+ )?(?:wi-?fi|internet|laptop|computer|pc|screen|battery|macbook) (?:is|"
            r"got|has)(?: \w+)? "
            r"(?:slow|dead|broken|stuck|frozen|overheating)\b|"
            r"\bmy (?:wi-?fi|internet|laptop|computer|pc) is (?:slow|dead|broken|stuck|frozen)\b|"
            r"\b(?:fix|repair|broken|install|uninstall|blue screen|not (?:turning on|working|"
            r"charging|booting|"
            r"starting)|wo ?n[o']?t (?:turn on|start|charge|boot)|keeps? (?:crashing|freezing|"
            r"restarting))\b")
# A fixed list: with free words, 'history of Dell students' would hide the brand.
HISTORY_TOPIC = (r"(?:(?:modern|ancient|world|western|islamic) )?(?:art|music|science|technology|"
                 r"philosophy|medicine|literature|economics|mathematics|architecture|law|religion|"
                 r"bangladesh|bengal|india|asia|europe|africa|america|islam)\b")
# History as a school subject. Any other question about history is about a price or a company.
_HISTORY = (r"(?<!\bfor )(?<!\bstudy )(?<!\bstudying )(?<!\bstudying the )"
            r"(?<!\bdegree in )(?<!\bmajoring in )\bhistory\b"
            rf"(?!(?: of {HISTORY_TOPIC})?(?:(?:/|, | and | or | & )\w+){{0,3}} "
            r"(?:class(?:es)?|courses?|lectures?|lessons?|students?|homework|assignments?|exams?|degrees?|major|teachers?|"
            r"professors?|essays?|projects?|school|college|university)\b)")
_NO_DATA = (r"\b(?:resale|ceo|founders?|founded|owners?|headquarters?|stock price|shares|fps|"
            r"frames per second|"
            r"benchmarks?|geekbench|cinebench|lifespan|failure rates?|reliab\w+|release dates?|"
            r"released|sold|"
            r"come out|launch(?:ed|ing)?|customer (?:service|support)|last (?:\w+ ){0,2}years?|"
            r"next (?:month|year)|"
            r"in (?:the )?future|prices? (?:drop|fall|rise|increase|go (?:up|down)))\b|"
            r"\b(?:good|better|best|bad|trusted) (?:company|brand)\b|"
            rf"{_HISTORY}|"
            r"\b(?:which|what) country\b|"
            r"\ban? \w+ company\b|\b(?:customers?|users|people|owners) (?:say|think|bought|buy)\b|"
            r"\b(?:after[- ]sales |repair )?service\b")
_MINE = (r"\b(?:it|its|this|that|these|those|they|them|first|second|third|1st|2nd|3rd|last|"
         r"which one|the one)\b|"
         r"\bthe (?:battery|screen|display|keyboard|speakers?|webcam|touch ?pad|fans?|ports?|"
         r"price|weight|"
         r"graphics|processor|memory|ram|storage|build)\b")

# 'Which english course is best?' asks about the course. 'Best for a law degree' does not.
_ABOUT_A_COURSE = (rf"{_START}(?:suggest|recommend|which|what|best|should i take|"
                   r"how (?:long|hard|much))\b"
                   r"(?: (?!(?:for|ram|memory|storage)\b)\w+){0,5} (?:courses?|degrees?|exams?)\b|"
                   r"\b(?:courses?|classes) near me\b")

# Laptop makers people ask for. Those that are in the data are taken out in chat.py.
OTHER_BRANDS = {"walton", "sony", "doel", "compaq", "ibm", "hasee", "vizio", "itel", "philips",
                "benq", "clevo", "sager", "machenike", "mechrevo", "thunderobot", "haier"}


def outside(text: str, listed: bool, named: bool) -> str | None:
    """An honest answer when the question is not one this chatbot can answer, or None.

    listed: laptops are on the page, so 'it' can mean one of them. named: a brand or model is named.
    """
    low = text.lower().strip()
    if re.match(r"(?:(?:and|so|ok|okay|but)[\s,]+)?(?:what|how) about\b", low):
        return None
    if re.search(_ALWAYS, low) and not re.search(_ASKS_FOR_ONE, low):
        return f"I can't help with that. {ONLY}"
    if not re.search(_LAPTOP, low):
        if m := re.match(rf"{_BEFORE}(?P<it>{_PRODUCTS})\b{_PART}", low):
            return f"I don't know about “{m['it']}”: I only have data about laptops. {ONLY}"
        if m := re.match(rf"{_BEFORE}(?P<it>{_MEDIA})\b{_PART}", low):
            before = low[:m.start("it")]
            if re.search(r"\b(?:best|good|better|suggest|recommend|which|what|top)\b", before):
                return f"I don't know about “{m['it']}”: I only have data about laptops. {ONLY}"
    if not (listed or named or re.search(_LAPTOP, low)) and re.search(_ABOUT_A_COURSE, low):
        return f"I don't know about courses or exams: I only have data about laptops. {ONLY}"
    asks_for_one = re.search(_ASKS_FOR_ONE, low)
    if re.search(_TROUBLE, low) and not asks_for_one and (
            re.search(_QUESTION, low)
            or re.search(r"\bmy (?:laptop|computer|pc|screen|macbook|wi-?fi|internet)\b", low)):
        return ("I don't know how to repair or set up a laptop, and a wrong guess could do harm. "
                f"{ONLY}")
    if not re.search(_QUESTION, low) and not re.search(_KNOWLEDGE, low):
        return None
    if re.search(_NO_DATA, low) and not asks_for_one:
        return ("I don't know. My data has no release dates, benchmark results, failure rates, "
                "resale "
                f"values, forecasts or company facts. {ONLY}")
    if asks_for_one:
        return None
    if re.search(_MINE, low):
        return None if listed else ("I don't know which laptop you mean: there are none on the "
                                    "page yet. "
                                    "Tell me your use and budget first, then ask about one of "
                                    "them.")
    if re.search(_KNOWLEDGE, low) or (re.search(_WORLD, low) and not named):
        return f"I don't know the answer to that. {ONLY}"
    return None


# What a question about one laptop is about, and the words reviewers use for it.
_IN_REVIEWS = (
    (r"nois\w+|loud|quiet|silent|fans?", r"quiet|silent|nois|loud|\bfans?\b", "noise"),
    (r"hot|heat\w*|overheat\w*|warm|cool\w*|temperature", r"temperature|heat|\bhot\b|cool|warm",
     "heat"),
    (r"keyboards?|typing|keys", r"keyboard|\bkeys?\b|typing", "the keyboard"),
    (r"speakers?|sound|audio", r"speaker|sound|audio", "the sound"),
    (r"webcam|camera", r"webcam|camera", "the webcam"),
    (r"touch ?pad|track ?pad", r"touch ?pad|click ?pad|track ?p", "the touchpad"),
    (r"ports?|usb|hdmi|thunderbolt|ethernet|jack", 
     r"\bports?\b|usb|hdmi|thunderbolt|displayport|ethernet|rj45|jack",
     "ports"),
    (r"build|sturdy|durable|strong|solid|tough", r"sturdy|robust|stable|solid|rigid|build|case|"
        r"chassis", "the build"),
    (r"upgrad\w+", r"upgrad|sodimm|slots?|expandable|maintenance|serviceab", "upgrades"),
    (r"wi-?fi|wireless|bluetooth", r"wi-?fi|wlan|bluetooth", "wireless"),
    (r"finger ?print|face unlock", r"finger ?print|facial|ir camera|hello", "unlocking"),
    (r"pen|stylus", r"\bpen\b|stylus", "a pen"),
    (r"backlit|backlight|numpad", r"backlit|illuminat|numpad", "that"),
    (r"battery|charg\w+", r"battery|runtime|charg", "the battery"),
    (r"screen|display|colou?rs?|bright\w*", r"display|screen|panel|bright|colou?r|contrast", "the "
        "screen"),
)


def from_review(question: str, pros: list[str], cons: list[str], reviewed: bool,
                strict: bool = False, quote: bool = True) -> str:
    """What the laptop's own review says about the question, or that this is not known."""
    for asked, words, name in _IN_REVIEWS:
        if not re.search(rf"\b(?:{asked})\b", question, re.I):
            continue
        if not reviewed:
            return f"I don't know about {name}: this laptop has no review in my data. "
        good = [p for p in pros if re.search(words, p, re.I)][:3]
        bad = [c for c in cons if re.search(words, c, re.I)][:3]
        if not good and not bad:
            return f"I don't know about {name}: its review summary doesn't mention it. "
        start, between, end = ("“", "”, “", "”") if quote else ("", ", ", "")
        said = [f"liked {start}{between.join(good)}{end}"] if good else []
        said += [f"complained about {start}{between.join(bad)}{end}"] if bad else []
        return f"About {name}, its review {' and '.join(said)}. "
    if strict or re.search(r"\b(?:good|better|best|worth|okay|ok|recommend\w*|why|about|details?|"
                           r"more|score)\b|"
                           r"\b(?:first|second|third|fourth|fifth|last|1st|2nd|3rd|4th|"
                           r"5th)(?: one| laptop)?\W*$", question, re.I):
        return ""
    return "I don't know that: it is not in my data. Here is what I do know. "


# Free text of the listing: which column answers, and the name for it.
_IN_LISTING = (
    (r"ports?|usb|hdmi|thunderbolt|ethernet|jacks?|card reader|wi-?fi|bluetooth", "connectivity",
     "ports and wireless"),
    (r"webcam|camera", "camera", "webcam"),
    (r"speakers?|backlit|backlight|keyboard light|numpad|finger ?print", "extras", "extras"),
)


def from_listing(question: str, listed: dict[str, str]) -> str:
    """Quotes the listing about ports, webcam or keyboard, which can be incomplete."""
    for asked, column, name in _IN_LISTING:
        if re.search(rf"\b(?:{asked})\b", question, re.I) and listed.get(column):
            text = listed[column]
            if len(text) > 300:
                text = text[:300].rsplit(",", 1)[0] + " …"
            return f"The listing says for {name}: {text}. "
    return ""


def is_question(text: str) -> bool:
    return bool(re.search(_QUESTION, text.lower()))
