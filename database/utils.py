"""Text normalization, track title cleaning, country ISO mapping, and credit role classification."""

from __future__ import annotations

import re
import unicodedata

def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    s = unicodedata.normalize("NFKD", value)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s


_TRACK_SUFFIX_RE = re.compile(
    r"\s*(?:"
    r"[\(\[]\s*(?:feat\.?|ft\.?|featuring|live|ao vivo|remaster(?:ed)?|acoustic|acustico|acústico|"
    r"mono|stereo|radio edit|single version|album version|bonus track|deluxe|demo|edit|mix|remix|"
    r"\d{4}\s*(?:remaster|mix|version|edition)?)[^\)\]]*[\)\]]"
    r"|\s+-\s+(?:live|ao vivo|remaster(?:ed)?|acoustic|acustico|acústico|mono|stereo|"
    r"radio edit|single version|album version|bonus track|demo|\d{4}\s*(?:remaster|mix|version)?).*$"
    r")",
    re.IGNORECASE,
)


def clean_track_title(title: str | None) -> str:
    """Strips live/remaster/featuring suffixes so track titles match canonical MB recordings/works."""
    if not title:
        return ""
    prev = title.strip()
    for _ in range(3):
        cleaned = _TRACK_SUFFIX_RE.sub("", prev).strip(" -–—")
        if cleaned == prev or not cleaned:
            break
        prev = cleaned
    return prev or title.strip()


COUNTRY_NAME_TO_ISO: dict[str, str] = {
    "brazil": "BR",
    "brasil": "BR",
    "us": "US",
    "usa": "US",
    "united states": "US",
    "uk": "GB",
    "united kingdom": "GB",
    "great britain": "GB",
    "england": "GB",
    "germany": "DE",
    "france": "FR",
    "italy": "IT",
    "spain": "ES",
    "portugal": "PT",
    "japan": "JP",
    "canada": "CA",
    "australia": "AU",
    "new zealand": "NZ",
    "argentina": "AR",
    "chile": "CL",
    "colombia": "CO",
    "peru": "PE",
    "uruguay": "UY",
    "mexico": "MX",
    "cuba": "CU",
    "jamaica": "JM",
    "netherlands": "NL",
    "belgium": "BE",
    "switzerland": "CH",
    "austria": "AT",
    "sweden": "SE",
    "norway": "NO",
    "denmark": "DK",
    "finland": "FI",
    "iceland": "IS",
    "ireland": "IE",
    "poland": "PL",
    "czech republic": "CZ",
    "hungary": "HU",
    "greece": "GR",
    "russia": "RU",
    "ussr": "RU",
    "ukraine": "UA",
    "turkey": "TR",
    "israel": "IL",
    "south africa": "ZA",
    "nigeria": "NG",
    "india": "IN",
    "south korea": "KR",
    "china": "CN",
}


def normalize_country_code(value: str | None) -> str | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    low = normalize_text(raw)
    if low in COUNTRY_NAME_TO_ISO:
        return COUNTRY_NAME_TO_ISO[low]
    if len(raw) == 2 and raw.isalpha():
        return raw.upper()
    return raw


def extract_year(date_str: str | None) -> int | None:
    if not date_str:
        return None
    m = re.match(r"(\d{4})", str(date_str).strip())
    if m:
        yr = int(m.group(1))
        if 1850 <= yr <= 2100:
            return yr
    return None


def classify_role(role: str | None) -> str:
    r = (role or "").lower()
    if any(k in r for k in ("produc", "executive")):
        return "Production"
    if any(k in r for k in ("mix", "master", "engineer", "record", "sound", "tech", "edit")):
        return "Engineering"
    if any(k in r for k in ("compos", "lyric", "written", "writer", "arrang", "author")):
        return "Composition"
    if any(k in r for k in ("art", "design", "photo", "cover", "sleeve", "illustrat", "layout")):
        return "Artwork"
    if any(k in r for k in ("studio", "recorded at", "mixed at", "mastered at", "company", "published")):
        return "Studio"
    if any(
        k in r
        for k in (
            "vocal",
            "guitar",
            "bass",
            "drum",
            "piano",
            "key",
            "synth",
            "sax",
            "trumpet",
            "violin",
            "cello",
            "percussion",
            "flute",
            "instrument",
            "perform",
            "feat",
            "choir",
            "orchestra",
            "organ",
            "horn",
            "string",
            "harp",
            "banjo",
            "harmonica",
        )
    ):
        return "Musician"
    return "Other"


