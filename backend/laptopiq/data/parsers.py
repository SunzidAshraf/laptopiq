"""Pure parsers that turn raw spec text into typed values.

Rule for every function here: return None when the text does not state the value.
Nothing is guessed, so None always means "unknown", never "no".
"""

from __future__ import annotations

import re

GB_PER_TB = 1024


# --- CPU -------------------------------------------------------------------

_CPU_MAKERS = (
    ("Intel", r"\bintel\b"),
    ("AMD", r"\bamd\b|\bryzen\b"),
    ("Apple", r"\bapple\b"),
    ("Qualcomm", r"\bqualcomm\b|\bsnapdragon\b"),
    ("MediaTek", r"\bmediatek\b"),
    ("Microsoft", r"\bmicrosoft\b"),
)

_CORE_WORDS = {
    "dual": 2, "quad": 4, "hexa": 6, "octa": 8, "deca": 10,
}


def cpu_maker(text: str | None) -> str | None:
    for name, pattern in _CPU_MAKERS:
        if re.search(pattern, text or "", re.I):
            return name
    return None


def cpu_name(text: str | None) -> str | None:
    """Short product name without clocks, power limits or chipset.

    'AMD Hexa Core Ryzen 5 - 7530U 4.5 Ghz Integrated SoC' -> 'AMD Ryzen 5 7530U'
    """
    t = re.split(
        r"\s\d{1,2}\s*c\b|,?\s\d+(?:\.\d+)?\s*GHz\b", text or "",
        maxsplit=1, flags=re.I,
    )[0]
    t = re.sub(r"\(\d{1,2}(?:st|nd|rd|th)\s+Gen\)", " ", t, flags=re.I)
    t = re.sub(r"\b(?:dual|quad|hexa|octa|deca)[\s\-]*core\b", " ", t, flags=re.I)
    t = re.sub(r"\b(i[3579])\s*-\s*(?=\d)", r"\1-", t)
    t = re.sub(
        r"\b(Ryzen(?:\s+AI)?\s+[3579]|Ultra\s+X?[579]|Silver|Gold)\s*-\s*(?=\w)", r"\1 ", t,
        flags=re.I,
    )
    t = t.replace(" - ", " ")
    # A second maker name starts the chipset: '... i7-10870H Mobile Intel HM470'.
    t = re.sub(r"(?<=\w)\s+(?:Mobile\s+)?(?:Intel|AMD|Qualcomm|MediaTek)\s.*$", "", t)
    t = re.sub(r"\s+", " ", t).strip(" ,-")
    return t or (text or "").strip() or None


def cpu_family(text: str | None) -> str | None:
    """Marketing family, e.g. 'Core i7', 'Core Ultra 5', 'Ryzen 7', 'Ryzen AI 9', 'M3'."""
    t = text or ""
    if m := re.search(r"\bCore\s+Ultra\s+(?:X)?([579])\b", t, re.I):
        return f"Core Ultra {m[1]}"
    if m := re.search(r"\bi([3579])(?=[\s\-]|$)", t, re.I):
        return f"Core i{m[1]}"
    if re.search(r"\bCore\s+m[357]?\b", t, re.I):
        return "Core m"
    if m := re.search(r"\bRyzen\s+AI\s+(?:Max\+?\s+)?(?:PRO\s+)?([3579])\b", t, re.I):
        return f"Ryzen AI {m[1]}"
    if re.search(r"\bRyzen\s+AI\s+Max", t, re.I):
        return "Ryzen AI Max"
    if m := re.search(r"\bRyzen\s+(?:PRO\s+)?([3579])\b", t, re.I):
        return f"Ryzen {m[1]}"
    if re.search(r"\bApple\b", t, re.I) and (m := re.search(r"\bM([1-9])\b", t)):
        return f"M{m[1]}"
    if re.search(r"\bSnapdragon\s+X", t, re.I):
        return "Snapdragon X"
    if m := re.search(r"\b(Snapdragon|Celeron|Pentium|Athlon|Xeon|Atom)\b", t, re.I):
        return m[1].capitalize()
    if m := re.search(r"\bIntel\s+(?:Core\s+)?(?:Processor\s+)?(N\d{2,3})\b", t, re.I):
        return f"Intel {m[1].upper()}"
    if m := re.search(r"\bIntel\s+Core\s+([3579])\b", t, re.I):
        return f"Core {m[1]}"
    return None


def intel_core_generation(text: str | None) -> int | None:
    """Generation of an Intel 'Core iN' chip.

    The model number wins over a stated generation: the source labels an i5-1035G1 "1st Gen".
    """
    t = text or ""
    if not re.search(r"\bi[3579](?=[\s\-]|$)", t, re.I):
        return None
    m = re.search(r"\bi[3579]\s*-?\s*(\d{4,5})", t, re.I)
    if not m:
        stated = re.search(r"\((\d{1,2})(?:st|nd|rd|th)\s+Gen\)", t, re.I)
        return int(stated[1]) if stated else None
    number = m[1]
    if len(number) == 5:
        return int(number[:2])
    # Four digits: 1135G7 / 1235U / 1340P are gen 11-14, while 8250U is gen 8.
    return int(number[:2]) if number[0] == "1" else int(number[0])


def cpu_cores(text: str | None) -> int | None:
    t = text or ""
    if m := re.search(r"\b(\d{1,2})\s*c\s*/\s*\d{1,2}\s*t\b", t, re.I):
        return int(m[1])
    if m := re.search(r"\b(dual|quad|hexa|octa|deca)[\s\-]*core\b", t, re.I):
        return _CORE_WORDS[m[1].lower()]
    return None


# --- GPU -------------------------------------------------------------------

def split_kaggle_gpu(text: str | None) -> tuple[str | None, int | None]:
    """Split a Kaggle GPU string into (gpu name, system RAM in GB).

    The source column 'Capacity' is system RAM, but it was appended to the GPU name
    ("RTX 3050 16 GB"), which makes it look like video memory.
    """
    t = (text or "").strip()
    m = re.search(r"(?:^|\s)(\d+)\s*GB\s*$", t, re.I)
    if not m:
        return (t or None), None
    return (t[: m.start()].strip() or None), int(m[1])


def clean_gpu_name(text: str | None) -> str | None:
    """Keep the product name, drop clocks, drivers and VRAM notes."""
    if not text:
        return None
    name = re.split(r"\s+-\s+[\d.]+\s*(?:GB|MB)\s*VRAM|\s*,", text, maxsplit=1)[0]
    name = re.sub(r"\bni?vidia\b", "NVIDIA", name, flags=re.I)
    name = re.sub(r"\bgeo?force\b", "GeForce", name, flags=re.I)
    # 'RTX3050Ti' -> 'RTX 3050 Ti', so a keyword search for the usual spelling finds it.
    name = re.sub(r"\b(RTX|GTX|RX)\s?(\d{3,4})", r"\1 \2", name, flags=re.I)
    name = re.sub(r"\bMX\s(\d{3})", r"MX\1", name, flags=re.I)
    name = re.sub(r"\b(\d{4})\s?Ti\b", r"\1 Ti", name, flags=re.I)
    return re.sub(r"\s+", " ", name).strip() or None


def gpu_vram_gb(text: str | None) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(GB|MB)\s*VRAM", text or "", re.I)
    if not m:
        return None
    if m[2].upper() == "MB":
        # "1.024 MB" uses a dot as thousands separator.
        megabytes = float(m[1].replace(".", ""))
        return megabytes / 1024 if megabytes >= 256 else None  # "12 MB" is a source typo
    return float(m[1])


_GPU_DEDICATED = re.compile(
    r"nvidia|geforce|quadro|\brtx\b|\bgtx\b|\bmx\s?\d{3}\b"
    r"|vega\s+m\b|radeon\s+pro\s+(?:\d|vega|wx?\s?\d)"
    r"|\brx\s?\d{3,4}|\br[579]\s+m\d{3}|iris\s+xe\s+max"
    r"|radeon\s+(?:5[2-5]0|535|6[2-3]\d)(?:x|dx)?\b"
    r"|\barc\s+(?:pro\s+)?a\d{2,3}",
    re.I,
)
_GPU_INTEGRATED = re.compile(
    r"integrated|\buhd\b|(?<!radeon )\bhd\b|\biris\b|intel\s+graphics|\bigpu\b"
    r"|\barc\s+(?:graphics\s+)?(?:1[34]0[tv]|b3\d0|\d+-core)|\barc\s+graphics"
    r"|vega\s*\d{1,2}\b|radeon\s+\d{3}m\b|radeon\s+80[56]0s\b"
    r"|radeon\s+graphics"
    r"|adreno|\bapple\b|\bm[1-5]\b|mali|powervr",
    re.I,
)


def gpu_type(name: str | None) -> str | None:
    """'dedicated', 'integrated' or None when the name is ambiguous ('AMD Radeon')."""
    if not name:
        return None
    if re.search(r"integrated", name, re.I):
        return "integrated"
    if _GPU_DEDICATED.search(name):
        return "dedicated"
    if _GPU_INTEGRATED.search(name):
        return "integrated"
    return None


# --- Memory and storage ----------------------------------------------------

def ram_gb(text: str | None) -> float | None:
    """First stated capacity. Values such as 15.6 GB are usable memory; snap to installed."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(TB|GB)\b", text or "", re.I)
    if not m:
        return None
    value = float(m[1]) * (GB_PER_TB if m[2].upper() == "TB" else 1)
    if value != int(value):
        for size in (4, 8, 12, 16, 24, 32, 48, 64, 96, 128):
            if 0 <= size - value <= size * 0.08:
                return float(size)
    return value


def _to_gb(value: str, unit: str | None) -> float | None:
    number = float(value)
    if unit is None:
        # "SSD: 512, M.2": the unit is missing; only accept standard GB sizes.
        return number if number in {32, 64, 128, 256, 512} else None
    return number * GB_PER_TB if unit.upper() == "TB" else number


def is_kaggle_storage(text: str | None) -> bool:
    return bool(re.match(r"(?:SSD|HDD):", text or ""))


def kaggle_storage(text: str | None) -> tuple[float | None, float | None]:
    """(ssd_gb, hdd_gb) from strings such as 'SSD: 256 GB, M.2; HDD: 1 TB, 5400 RPM'."""
    out: dict[str, float | None] = {"SSD": None, "HDD": None}
    for kind, value, unit in re.findall(
        r"\b(SSD|HDD):\s*(\d+(?:\.\d+)?)\s*(TB|GB)?\b", text or "", re.I
    ):
        gb = _to_gb(value, unit or None)
        if kind.upper() == "HDD" and gb is not None and gb < 32:
            gb = None  # "HDD: 1 GB" is a source typo; do not guess the intended size
        if kind.upper() == "SSD" and gb is not None and gb < 8:
            gb = None
        out[kind.upper()] = gb
    return out["SSD"], out["HDD"]


def nbc_storage_gb(text: str | None) -> float | None:
    """Capacity from Notebookcheck strings: 'Samsung PM981 , 1024 GB , 899 GB free'."""
    t = re.sub(r"\d+(?:\.\d+)?\s*[TG]B\s+free", "", text or "", flags=re.I)
    for part in t.split(","):
        if m := re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(TB|GB)\s*", part, re.I):
            return _to_gb(m[1], m[2])
    # Fall back to a capacity inside the drive name: 'Netac S930E 1TB'.
    if m := re.search(r"\b(\d+(?:\.\d+)?)\s*(TB|GB)\b", t, re.I):
        return _to_gb(m[1], m[2])
    return None


def has_second_drive(text: str | None) -> bool:
    """True when Notebookcheck lists another drive, so the parsed size is only a minimum."""
    return bool(re.search(r"\bsecondary\b|,\s*plus\s+\d|\+\s*[A-Z0-9]", text or "", re.I))


# --- Display ---------------------------------------------------------------

def screen_inches(text: str | None) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\.?\s*inch", text or "", re.I)
    return float(m[1]) if m else None


def resolution(text: str | None) -> tuple[int | None, int | None]:
    m = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", text or "", re.I)
    return (int(m[1]), int(m[2])) if m else (None, None)


def refresh_hz(text: str | None) -> int | None:
    values = [int(v) for v in re.findall(r"(\d{2,3})\s*Hz", text or "", re.I)]
    values = [v for v in values if 48 <= v <= 500]
    return max(values) if values else None


def panel_type(text: str | None) -> str | None:
    t = text or ""
    for label, pattern in (
        ("OLED", r"OLED"),
        ("Mini-LED", r"mini[\s\-]?led"),
        ("IPS", r"\bIPS\b"),
        ("TN", r"\bTN\b"),
        ("VA", r"\b[SW]?VA\b"),
    ):
        if re.search(pattern, t, re.I):
            return label
    return None


def touchscreen(text: str | None, source: str) -> bool | None:
    t = text or ""
    if source == "kaggle":
        flag = re.search(r",\s*(Yes|No)\s*$", t)
        return None if not flag else flag[1] == "Yes"
    # Notebookcheck mentions touch only when present, so silence stays unknown.
    return True if re.search(r"touchscreen|capacitive", t, re.I) else None


def brightness_nits(text: str | None) -> float | None:
    values = [float(v) for v in re.findall(r"(\d{3,4})\s*-?\s*nits?\b", text or "", re.I)]
    values = [v for v in values if 100 <= v <= 2000]
    return values[0] if values else None


# --- Battery ---------------------------------------------------------------

def battery_wh(text: str | None) -> float | None:
    """Battery capacity. Adapter power ('65 W AC Adapter') is deliberately not matched."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*Wh\b", text or "")
    value = float(m[1]) if m else None
    return value if value is not None and 10 <= value <= 120 else None
