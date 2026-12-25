"""Rough speed order of graphics cards and processors, 0 to 100, read from their names.

These are this project's own estimates. They are not benchmark results, and they ignore cooling and
power limits. They are only used to order laptops, and the user is told that.
"""

from __future__ import annotations

import re

NVIDIA = {
    "RTX 5090": 100, "RTX 4090": 96, "RTX 5080": 92, "RTX 4080": 86, "RTX 5070 Ti": 85,
    "RTX 3080 Ti": 76, "RTX 5070": 74, "RTX 3080": 72, "RTX 4070": 70, "RTX 5060": 68,
    "RTX 3070 Ti": 67, "RTX 4060": 64, "RTX 3070": 63, "RTX 2080": 59, "RTX 5050": 56,
    "RTX 4050": 55, "RTX 3060": 54, "RTX 2070": 52, "RTX 3050 Ti": 46, "RTX 2060": 45,
    "RTX 3050": 42, "RTX 2050": 36,
    "GTX 1080": 52, "GTX 1070": 44, "GTX 1660 Ti": 43, "GTX 1660": 40, "GTX 1650 Ti": 36,
    "GTX 1060": 36, "GTX 1650": 32, "GTX 1050 Ti": 25, "GTX 1050": 21,
    "MX570": 26, "MX550": 20, "MX450": 18, "MX350": 14, "MX330": 12, "MX250": 12, "MX150": 10,
    "MX230": 9, "MX130": 8, "MX110": 6,
}
_OTHER = (  # first match wins
    (r"RTX PRO 5000|RTX 5000 Ada", 88), (r"RTX 4000 Ada", 78), (r"RTX 3500 Ada", 70),
    (r"RTX A5500|RTX A5000|RTX 3000 Ada", 64), (r"RTX A4\d00", 60), (r"RTX A3000", 52),
    (r"RTX PRO 2000|RTX 2000 Ada", 52), (r"Quadro RTX [345]000", 50), (r"RTX A2000", 42),
    (r"RTX (?:PRO )?1000|RTX A1000", 40), (r"RTX A500|RTX 500 Ada", 30),
    (r"\bT(?:1200|1000|2000)\b", 30), (r"\bT5\d0\b", 18), (r"Quadro P[2-5]\d00", 32),
    (r"Quadro|\bP\d{3,4}\b", 14),
    (r"RX 7[67]\d0", 60), (r"RX 68\d0", 66), (r"RX 67\d0", 58), (r"RX 66\d0", 51),
    (r"RX 65\d0", 39), (r"RX 5[67]00", 44), (r"RX 5[35]00", 32), (r"RX 5[678]0", 16),
    (r"Arc A[57]\d0", 46), (r"Arc A3\d0", 26),
    (r"Radeon 890M|Arc.*140[VT]|Arc.*(?:8-Core|Xe3)", 24), (r"780M|860M|880M", 22),
    (r"\bArc\b", 20), (r"680M|X1-85|X2", 18), (r"660M|840M|760M|740M|X1-45", 13),
    (r"Iris Xe|Iris X\b", 12), (r"Vega (?:7|8|10|11)\b", 8), (r"Iris", 7),
)


def gpu_score(gpu: str | None, gpu_type: str | None, cpu_family: str | None = None) -> float | None:
    if not gpu:
        return None
    if re.match(r"M\d", cpu_family or ""):
        base = {"M1": 24, "M2": 27, "M3": 31, "M4": 36, "M5": 42}.get((cpu_family or "")[:2], 24)
        return base + (18 if "Max" in gpu else 9 if "Pro" in gpu else 0)
    if m := re.search(r"\b(RTX|GTX)\s*(\d{4})(?:\s*(Ti))?\b(?! Ada)", gpu, re.I):
        number, ti = m[2], " Ti" if m[3] else ""
        for kind in ("RTX", "GTX"):  # a few listings mix up RTX and GTX
            for name in (f"{kind} {number}{ti}", f"{kind} {number}"):
                if name in NVIDIA:
                    return NVIDIA[name]
    if m := re.search(r"\bMX\s?(\d{3})\b", gpu, re.I):
        return NVIDIA.get(f"MX{m[1]}", 10)
    for pattern, score in _OTHER:
        if re.search(pattern, gpu, re.I):
            return score
    return 8 if gpu_type == "dedicated" else 4


def at_least_as_fast(name: str) -> tuple[str, ...]:
    """'RTX 4060' gives RTX 4060 and every RTX or GTX card this project puts at or above it."""
    floor = NVIDIA.get(name)
    if floor is None:
        return (name,)
    return tuple(n for n, score in NVIDIA.items() if score >= floor and not n.startswith("MX"))


def cpu_score(name: str | None, family: str | None, generation: float | None) -> float | None:
    """Class of the processor (i5, Ryzen 7) and how recent it is, in equal parts."""
    if not name or not family:
        return None
    classes = (
        (r"Core Ultra 9|Core i9|Ryzen 9|Ryzen AI 9|Ryzen AI Max|Xeon", 100),
        (r"Core Ultra 7|Core i7|Core 7|Ryzen 7|Ryzen AI 7", 80),
        (r"Core Ultra 5|Core i5|Core 5|Ryzen 5|Ryzen AI 5|Snapdragon X", 60),
        (r"Core i3|Core 3|Ryzen 3", 35), (r"Core m", 15),
        (r"Celeron|Pentium|Athlon|Atom|N\d{2,3}|Snapdragon", 5),
    )
    if m := re.match(r"M(\d)", family):
        return min(100, 72 + 5 * int(m[1]) + (6 if re.search("Pro|Max", name) else 0))
    level = next((score for pattern, score in classes if re.search(pattern, family)), None)
    if level is None:
        return None
    if level <= 15:
        return level
    if generation and generation == generation:
        recent = (generation - 5) / 9 * 100
    elif re.search(r"Ultra|Ryzen AI|Snapdragon X|Core [357]$", family):
        recent = 100
    elif m := re.search(r"Ryzen \d (?:PRO )?(\d)\d{2,3}", name):
        # 7520U and 7320U are older designs sold under a newer number.
        recent = 45 if re.search(r"7[35]20", name) else (int(m[1]) - 2) / 6 * 100
        recent = 100 if re.search(r"Ryzen \d (?:PRO )?\d{3}\b", name) else recent
    else:
        recent = 40
    power = 5 if re.search(r"\d(?:HX|HS|H|HK)\b", name) else -5 if re.search(
        r"\d(?:Y|G[14])\b", name) else 0
    return max(0.0, min(100.0, 0.5 * level + 0.5 * max(0, min(100, recent)) + power))
