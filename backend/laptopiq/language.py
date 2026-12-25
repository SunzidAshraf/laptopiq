"""Small repairs before a message is read: Bangla words, and spelling mistakes in known words."""

from __future__ import annotations

import re
from collections.abc import Collection
from difflib import SequenceMatcher

_BANGLA = {
    "ল্যাপটপ": "laptop", "গেমিং": "gaming", "গেম": "gaming", "হাজার": "hajar", "লাখ": "lakh",
    "লক্ষ": "lakh", "টাকা": "taka", "মধ্যে": "moddhe", "ভিতরে": "moddhe", "বাজেট": "budget",
    "পড়াশোনা": "study", "বিশ্ববিদ্যালয়": "university", "হালকা": "light",
    "সস্তা": "cheap", "কম দামি": "cheap", "প্রোগ্রামিং": "programming", "অফিস": "office",
    "ভিডিও এডিটিং": "video editing", "ব্যাটারি": "battery", "ইঞ্চি": "inch", "র‍্যাম": "ram",
    "র্যাম": "ram", "জিবি": "gb",
}
_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_KNOWN_MISTAKES = {"labtop": "laptop", "leptop": "laptop", "laptob": "laptop", "lapto": "laptop",
                   "latop": "laptop", "leveno": "lenovo", "gmaing": "gaming", "rma": "ram"}
_WORDS = (
    "laptop", "under", "below", "budget", "gaming", "programming", "university", "student",
    "touchscreen", "graphics", "processor", "storage", "memory", "cheaper", "lighter", "cheapest",
    "compare", "windows", "between", "powerful", "lenovo", "asus", "samsung", "gigabyte", "infinix",
    "huawei", "microsoft", "alienware", "thinkpad", "ideapad", "macbook", "vivobook", "zenbook",
    "victus", "pavilion", "inspiron", "latitude", "elitebook", "probook", "predator", "legion",
    "chromebook", "business", "travel", "photoshop", "machine", "learning", "dollars",
)


def bangla(text: str) -> str:
    """Bangla script to the words the rules know. Other Bangla words stay, and count as unused."""
    if not re.search("[\u0980-\u09ff]", text):
        return text
    for word in sorted(_BANGLA, key=len, reverse=True):
        text = text.replace(word, f" {_BANGLA[word]} ")
    return re.sub(r"\s+", " ", text.translate(_DIGITS)).strip()


def spelling(text: str, real_words: Collection[str]) -> tuple[str, list[str]]:
    """Correct near misses of important words. Real words are never changed."""
    notes: list[str] = []

    def fix(match: re.Match[str]) -> str:
        word = match[0].lower()
        best = _KNOWN_MISTAKES.get(word)
        if best is None:
            if word in real_words or any(w.startswith(word) or word.startswith(w) for w in _WORDS):
                return match[0]
            ratio, best = max((SequenceMatcher(None, word, w).ratio(), w) for w in _WORDS)
            if ratio < 0.84:
                return match[0]
        notes.append(f"I read \u201c{match[0]}\u201d as \u201c{best}\u201d.")
        return best

    return re.sub(r"\b[a-zA-Z]{3,}\b", fix, text), notes
