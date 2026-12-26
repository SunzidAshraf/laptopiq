"""Data for a public demo: the same laptops, with no review text.

The reviews belong to their publisher, so the demo never contains them. Each liked or disliked point
is replaced by one of the short labels below, or left out when none fits. The labels are fixed here,
so nothing else can get through.

    python -m laptopiq.data.demo --download
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

from laptopiq.search import vectors as vec

_GOOD = r"\b(?:long|good|great|excellent|very|outstanding|solid|strong|impressive|fantastic)\b"
_WEAK = (r"decent|respectable|improved|acceptable|adequate|average|moderate|mediocre|sufficient|"
         r"\bok(?:ay)?\b|better|longer|satisfactory|passable")
_NOT = r"\bnot?\b|\bwithout\b|n't\b|\bcannot\b"
_BUSY = r"load|gaming|games?|stress|turbo|performance mode|video|full speed"

# label: what the point says, what it must not say
LIKED: dict[str, tuple[str, str]] = {
    "quiet": (r"\b(?:quiet\w*|silent\w*|noiseless|inaudible|passive(?:ly)? cool\w*|fanless)\b|"
              r"low (?:fan |operating |system )?noise", rf"{_NOT}|not quiet|speaker|click|key"),
    "keyboard": (r"\b(?:keyboard|input devices?|typing)\b", rf"{_NOT}|{_WEAK}|backli|illuminat|"
                 r"light|rgb|full-size|numeric|spill|replac|detach|optional|membrane|per-key"),
    "long battery life": (rf"(?=.*(?:battery|runtimes?|endurance))(?=.*{_GOOD})",
                          rf"{_NOT}|{_WEAK}|removable|replac|exchang|charg"),
    "bright display": (r"(?=.*\bbright\b)(?=.*(?:display|screen|panel|oled|ips))|high brightness",
                       rf"{_NOT}|keyboard|{_WEAK}"),
    "good display": (rf"(?=.*(?:display|screen|panel))(?=.*(?:{_GOOD}|high-quality|beautiful|"
                     r"brilliant|gorgeous))", rf"{_NOT}|{_WEAK}|displayport|hinge|protect"),
    "good speakers": (r"(?=.*(?:speakers?|sound|audio))(?=.*(?:good|great|excellent|loud|powerful|"
                      r"full|strong|impressive|rich|outstanding))", rf"{_NOT}|{_WEAK}|jack|noise|placement"),
    "sturdy build quality": (
        r"(?=.*(?:case|chassis|build|body|housing|construction|workmanship|lid|design))(?=.*(?:"
        r"robust|sturdy|stable|solid|rigid|strong|high-quality|premium|well-made|excellent|"
        r"durable))|\brobust\b|\bsturdy\b|\brugged\b", rf"{_NOT}|{_WEAK}|hinge|keyboard|stand"),
    "accurate colors": (r"(?=.*(?:accura|true|full|high|good|excellent|wide|large|great|100))(?=.*"
                        r"(?:colou?r|srgb|dci-?p3|adobe ?rgb))", rf"{_NOT}|{_WEAK}|keyboard|light"),
    "cool surface temperatures": (
        r"(?=.*(?:temperature|\bheat))(?=.*(?:\blow|cool|moderate|barely|hardly|minimal))|"
        r"(?:stays|remains|keeps|hardly|barely|runs?).{0,18}(?:cool|warm|heat)",
        r"n't\b|\bload\b.*high"),
    "upgradeable memory storage": (
        r"upgrad\w*|expandab\w*|sodimm|so-dimm|(?:easy|good|great|simple|excellent|many).{0,18}"
        r"(?:maintenance|serviceab\w*|maintain|repair)|(?:maintenance|service).{0,12}(?:friendly|"
        r"easy|options)|(?:two|2x?|dual|second|three|free|extra|additional).{0,14}(?:slots?|m\.2)",
        rf"{_NOT}|limited|sim|card"),
    "thin and light": (r"\b(?:lightweight|light weight|low weight|slim|thin|portable|very light|"
                       r"ultralight|extremely light|relatively light|comparatively light)\b",
                       rf"{_NOT}|bezel|frame|border|power adapter|adapter|edges"),
    "touchpad": (r"(?=.*(?:touch ?pad|click ?pad|track ?pad))(?=.*(?:good|great|large|big|precise|"
                 r"excellent|smooth|comfortable|responsive|huge|spacious|haptic))", rf"{_NOT}|{_WEAK}"),
    "many ports": (r"(?=.*(?:\bports?\b|connect\w+|interfaces?|selection))(?=.*(?:many|lots|plenty|"
                   r"good|great|wide|numerous|versatile|excellent|generous|variety|rich|comprehensive))",
                   rf"{_NOT}|{_WEAK}|sodimm|wireless|wi-?fi|wlan|lte"),
    "good webcam": (r"(?=.*(?:webcam|camera))(?=.*(?:good|great|high|excellent|sharp|1080|fhd|full.?"
                    r"hd|1440|qhd|[4-9] ?mp|decent quality))", rf"{_NOT}|shutter|cover|card"),
    "USB-C charging": (r"(?=.*(?:usb|type)-?.?c)(?=.*(?:charg|power|pd))|power delivery", _NOT),
    "pen support": (r"\b(?:stylus|pen)\b|digitizer", _NOT),
    "gaming performance": (r"(?=.*(?:gaming|games?|fps|frame rates?|3d|gpu|graphics))(?=.*(?:"
                           r"performance|smooth|high|strong|powerful|good|fast|excellent))",
                           rf"{_NOT}|{_WEAK}|light|quiet|switch|design|price|ratio|fan|low|integrated"),
    "high system performance": (
        r"(?=.*(?:performance|processor|cpu|fast|powerful))(?=.*(?:good|great|high|excellent|strong|"
        r"powerful|very|outstanding|impressive|top|fast))(?=.*(?:performance|processor|cpu))",
        rf"{_NOT}|{_WEAK}|gpu|graphics|gaming|3d|ssd|price|per-?.?watt|ratio|wi-?fi|wlan|wireless|rtx|gtx|quality"),
    "fast SSD": (r"(?=.*(?:ssd|storage|drive))(?=.*(?:fast|quick|swift|pcie|nvme))", _NOT),
    "matte display": (r"\bmatte?\b|anti-?.?(?:glare|reflect\w*)|non-?.?(?:glare|reflect\w*)",
                      r"case|lid|keyboard|surfaces?|\bnot\b"),
    "price-performance ratio": (r"price|inexpensive|affordable|cheap|value|low cost",
                                rf"{_NOT}|high price|upgrade|picture"),
    "low power consumption": (r"(?=.*(?:power|energy|consum|per-watt))(?=.*(?:low|efficien|econom|"
                              r"moderate|frugal|high performance-per))", rf"{_NOT}|adapter|supply|display|screen|panel|lcd"),
    "fingerprint reader": (r"finger-?.?print", rf"{_NOT}|magnet|smudge|resist|prone|deter|hide"),
    "high contrast": (r"(?=.*contrast)(?=.*(?:high|good|great|excellent|strong|very))|black (?:level|"
                      r"value)s?|\boled\b", rf"{_NOT}|{_WEAK}|low contrast"),
    "backlit keyboard": (r"(?=.*(?:keyboard|keys?\b))(?=.*(?:backli|illuminat|light|rgb))",
                         rf"{_NOT}|lightweight|optional"),
    "numpad": (r"numpad|number pad|numeric (?:key)?pad|numeric keypad|num ?block", _NOT),
    "fast Wi-Fi": (r"(?=.*(?:wi-?fi|wlan|wireless))(?=.*(?:fast|good|stable|excellent|great|quick|"
                   r"high|strong|very|[67]e?\b))", rf"{_NOT}|{_WEAK}|charg"),
    "LTE": (r"\b(?:lte|4g|5g|wwan|sim)\b", _NOT),
    "card reader": (r"\b(?:(?:micro)?sd|card)\b.{0,12}(?:reader|slot)", rf"{_NOT}|smart ?card|slow"),
    "elegant design": (r"(?=.*(?:design|look|appearance|aesthetic))(?=.*(?:sleek|elegant|attractive|"
                       r"modern|stylish|beautiful|chic|appealing|timeless|nice|great))",
                       rf"{_NOT}|keyboard|speaker"),
}
DISLIKED: dict[str, tuple[str, str]] = {
    "loud under load": (rf"(?=.*(?:\bloud|nois[ey]|audible))(?=.*(?:{_BUSY}))", r"speaker|\bnot loud"),
    "noisy fans": (r"(?=.*(?:\bloud|nois[ey]|audible|annoying|whir|always|constant))(?=.*(?:fans?\b|"
                   r"noise|operation|cooling))", rf"speaker|coil|{_BUSY}|\bnot loud"),
    "gets hot under load": (rf"(?=.*(?:temperature|\bhot\b|heat|warm))(?=.*(?:{_BUSY}))", ""),
    "gets warm": (r"high (?:\w+ ){0,2}temperatures|\bhot\b|gets? (?:very |quite )?warm|heats? up|"
                  r"heat development|warm surfaces?", rf"{_BUSY}"),
    "short battery life": (r"(?=.*(?:battery|runtimes?))(?=.*(?:short|poor|bad|weak|mediocre|meager|"
                           r"average|better|\blow(?:er)?\b|limited|disappoint|moderate|worse|longer|small))", "charg"),
    "dim display": (r"(?=.*(?:display|screen|panel|brightness|backlight))(?=.*(?:\bdim\b|dark|\blow(?:er)?\b|"
                    r"brighter|not .{0,12}bright|insufficient))", r"colou?r|contrast|pwm|keyboard|"
                    r"flicker|resolution|frequen|response"),
    "reflective display": (r"reflect|glossy|glare", r"case|lid|surfaces of|chassis"),
    "low contrast": (r"(?=.*contrast)(?=.*(?:\blow(?:er)?\b|poor|weak|bad|mediocre|better|below))", r"\bkey"),
    "less accurate colors": (r"(?=.*(?:colou?r|srgb))(?=.*(?:\blow(?:er)?\b|narrow|limited|poor|small|weak|"
                             r"reduced|pale|inaccura|washed|better|incomplete))|calibrat", ""),
    "screen flicker (PWM)": (r"\bpwm\b|flicker", r"\bno pwm"),
    "slow response times": (r"(?=.*respons)(?=.*(?:slow|long|high|poor))", r"touch|service"),
    "weak speakers": (r"(?=.*(?:speakers?|sound|audio))(?=.*(?:weak|poor|bad|mediocre|tinny|louder|"
                      r"better|quiet|thin|lack|\blow(?:er)?\b|average|disappoint|no bass))", r"fan|noise"),
    "poor webcam": (r"(?=.*(?:webcam|camera))(?=.*(?:poor|bad|weak|720|mediocre|\blow(?:er)?\b|average|better|"
                    r"grainy|disappoint|below))", r"shutter|cover"),
    "weak keyboard": (r"(?=.*(?:keyboard|\bkeys?\b|typing|key travel))(?=.*(?:spongy|small|soft|"
                      r"mediocre|poor|short|shallow|weak|flex|rattl|undersized|cramped|better|"
                      r"unusual|getting used))", r"backli|illuminat|light|click ?pad|touch ?pad|mouse"),
    "weak touchpad": (r"(?=.*(?:touch ?pad|click ?pad|track ?pad))(?=.*(?:spongy|small|imprecise|"
                      r"rattl|loud|poor|bad|weak|clatter|mediocre|better|jump|soft|cheap))", ""),
    "no keyboard backlight": (r"(?:\bno\b|without|missing|lacks?).{0,16}(?:backli|illuminat|keyboard "
                              r"light)", r"per-key|rgb"),
    "few ports": (r"(?=.*(?:\bports?\b|connect\w+|interfaces?|usb|hdmi|ethernet|rj45))(?=.*(?:only|"
                  r"few|limited|no\b|lack|missing|scarce))",
                  r"display ?port|power|charg|thunderbolt|wwan|wi-?fi|wireless|usb ?4|3\.\d|gen"),
    "no Thunderbolt": (r"(?:\bno\b|without|lacks?|missing).{0,12}thunderbolt", r"thunderbolt 5"),
    "no card reader": (r"(?:\bno\b|without|lacks?|missing).{0,18}(?:\bcard|\b(?:micro)?sd).{0,8}(?:reader|slot)",
                       r"smart"),
    "slow card reader": (r"(?=.*(?:\bcard|\b(?:micro)?sd).{0,8}reader)(?=.*(?:slow|weak|poor))", ""),
    "no fingerprint reader": (r"(?:\bno\b|without|lacks?|missing).{0,8}finger", ""),
    "hard to upgrade": (
        r"solder\w*|(?=.*(?:upgrad|expand|replac|exchang|maint|service|open))(?=.*(?:\bno\b|\bnot\b|"
        r"non|n't|cannot|limited|difficult|hard|few|hardly|impossible|complicated|poor|only))",
        r"battery|warranty|bios|update"),
    "flimsy build": (r"(?=.*(?:case|chassis|lid|base|hinges?|build|body|unit))(?=.*(?:flex|"
                     r"creak|wobbl|flims|plastic|rigid|stiff|weak|yield|bend|twist|sturdier|unstable|"
                     r"gap))", r"keyboard|colou?r|contrast"),
    "heavy": (r"\bheav(?:y|ier)\b|\bbulky\b|\bthick(?:er)?\b|high weight|large footprint",
              r"load|adapter|power supply|bezel|border|frame|throttl|bleed"),
    "expensive": (r"\bexpensive\b|\bpric(?:e)?y\b|high (?:\w+ )?price|\bcostly\b",
                  r"accessor|adapter|dock|upgrade"),
    "slows down under load": (r"throttl|performance (?:drops?|loss)|(?=.*performance)(?=.*(?:stress|"
                              r"battery|sustained|unplugged))", r"ssd|colou?r"),
    "slow Wi-Fi": (r"(?=.*(?:wi-?fi|wlan))(?=.*(?:slow|weak|poor|unstable|mediocre|fluctuat|below))",
                   ""),
    "high power consumption": (r"(?=.*(?:consum|energy|power draw))(?=.*high)", ""),
}
# When one review says both, the short labels would contradict each other, so neither is kept.
OPPOSITES = {
    "quiet": "noisy fans", "long battery life": "short battery life",
    "bright display": "dim display", "accurate colors": "less accurate colors",
    "good speakers": "weak speakers", "sturdy build quality": "flimsy build",
    "thin and light": "heavy", "touchpad": "weak touchpad", "keyboard": "weak keyboard",
    "high contrast": "low contrast", "matte display": "reflective display",
    "upgradeable memory storage": "hard to upgrade", "fast Wi-Fi": "slow Wi-Fi",
    "good webcam": "poor webcam", "price-performance ratio": "expensive",
    "many ports": "few ports", "backlit keyboard": "no keyboard backlight",
    "fingerprint reader": "no fingerprint reader", "card reader": "no card reader",
    "cool surface temperatures": "gets warm", "low power consumption": "high power consumption",
}
_RULES = {side: [(label, re.compile(yes, re.I), re.compile(no, re.I) if no else None)
                 for label, (yes, no) in rules.items()]
          for side, rules in (("pros", LIKED), ("cons", DISLIKED))}


def labels(points: str | None, side: str) -> list[str]:
    """The labels for one side ('pros' or 'cons') of a review, each once."""
    parts = [p.strip() for p in (points or "").split("|") if p.strip()]
    return [label for label, yes, no in _RULES[side]
            if any(yes.search(p) and not (no and no.search(p)) for p in parts)]


def both_sides(pros: str | None, cons: str | None) -> tuple[str, str]:
    """The stored form of one review: liked and disliked labels, without contradictions."""
    good, bad = labels(pros, "pros"), labels(cons, "cons")
    mixed = {(a, b) for a, b in OPPOSITES.items() if a in good and b in bad}
    return (" | ".join(x for x in good if x not in {a for a, _ in mixed}),
            " | ".join(x for x in bad if x not in {b for _, b in mixed}))


def build(source: Path, target: Path) -> dict[str, int]:
    """Copy the catalogue, with labels in place of the reviews. Returns what was written."""
    con = sqlite3.connect(":memory:")
    with sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True) as original:
        original.backup(con)
    original.close()
    rows = con.execute("SELECT id, summary, pros, cons, review FROM reviews").fetchall()
    # Single words in alphabetical order, only used to tell a rare word from a typing mistake.
    seen: dict[str, int] = {}
    for _, *texts in rows:
        for word in set(re.findall(r"[a-z]{3,}", " ".join(t or "" for t in texts[:3]).lower())):
            seen[word] = seen.get(word, 0) + 1
    words = " ".join(sorted(w for w, n in seen.items() if n >= 3))
    made = [(i, *both_sides(pros, cons)) for i, _, pros, cons, _ in rows]
    con.execute("DROP TABLE reviews_fts")
    con.execute("DROP TABLE reviews")
    con.execute("CREATE TABLE reviews (id INTEGER PRIMARY KEY REFERENCES laptops(id), "
                "summary TEXT, pros TEXT, cons TEXT, review TEXT NOT NULL)")
    con.executemany("INSERT INTO reviews VALUES (?, '', ?, ?, '')", made)
    con.execute("CREATE VIRTUAL TABLE reviews_fts USING fts5(summary, pros, content='reviews', "
                "content_rowid='id', tokenize='porter unicode61')")
    con.execute("INSERT INTO reviews_fts (reviews_fts) VALUES ('rebuild')")
    con.executemany("INSERT OR REPLACE INTO dataset_meta VALUES (?, ?)",
                    [("review_text", "labels"), ("words", words)])
    con.commit()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    con.execute("VACUUM INTO ?", [str(target)])  # a new file, so no deleted text is left in it
    con.close()
    return {"reviews": len(made), "with liked labels": sum(bool(p) for _, p, _ in made),
            "with disliked labels": sum(bool(c) for *_, c in made)}


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("../data/processed"))
    parser.add_argument("--out", type=Path, default=Path("../data/demo"))
    parser.add_argument("--download", action="store_true", help="download the 67 MB model")
    options = parser.parse_args()
    database = options.out / "laptopiq.db"
    print(build(options.data / "laptopiq.db", database))
    con = sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)
    vec.build(con, options.out, "reviews", vec.FastEmbedder(options.download))
    con.close()


if __name__ == "__main__":
    main()
