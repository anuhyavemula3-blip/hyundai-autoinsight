"""Tokenisation, light stemming and automotive query expansion shared by BM25 and the hashing embedder."""
from __future__ import annotations

import re

STOPWORDS = frozenset(
    """a an and are as at be but by can do does for from has have how i in is it its of on or our so than
    that the their there these they this to was we what when which who whom will with you your me my us
    about also any all each both more most other some such into over than then them very should would could
    tell give show list please between versus vs compare comparison difference differences hyundai car cars
    vehicle vehicles model models""".split()
)

_TOKEN = re.compile(r"[a-z0-9]+(?:[.\-/][a-z0-9]+)*")

# Groups of terms that mean the same thing in a brochure. Used for query expansion (BM25) and
# appended to hashing-embedder inputs so "mileage" can find "fuel efficiency (ARAI) 19 kmpl".
SYNONYM_GROUPS: list[set[str]] = [
    {"mileage", "fuel", "efficiency", "economy", "kmpl", "km/l", "arai"},
    {"power", "ps", "bhp", "hp", "kw", "horsepower", "output"},
    {"torque", "nm", "pull"},
    {"airbag", "airbags", "srs"},
    {"safety", "protection", "ncap", "adas", "esc", "abs", "isofix", "tpms"},
    {"adas", "lane", "collision", "autonomous", "radar", "smart sense", "sensing"},
    {"sunroof", "moonroof", "panoramic"},
    {"infotainment", "touchscreen", "display", "screen", "carplay", "android"},
    {"connected", "bluelink", "connectivity", "telematics"},
    {"seat", "seats", "seating", "upholstery"},
    {"ventilated", "cooled", "ventilation"},
    {"boot", "luggage", "cargo", "trunk"},
    {"transmission", "gearbox", "automatic", "manual", "dct", "ivt", "imt", "cvt", "at", "mt"},
    {"diesel", "crdi"},
    {"petrol", "gasoline", "gdi", "mpi", "kappa"},
    {"turbo", "t-gdi", "turbocharged"},
    {"wheel", "wheels", "alloy", "tyre", "tyres", "tire", "tires"},
    {"climate", "ac", "aircon", "air-conditioning", "hvac"},
    {"camera", "cameras", "parking", "sensors", "surround"},
    {"engine", "powertrain", "displacement", "cc"},
    {"dimensions", "length", "width", "height", "wheelbase", "clearance"},
    {"variant", "variants", "trim", "trims", "grade", "grades"},
    {"speaker", "speakers", "audio", "bose", "sound"},
]
_SYN_INDEX: dict[str, set[str]] = {}
for _g in SYNONYM_GROUPS:
    for _t in _g:
        _SYN_INDEX.setdefault(_t, set()).update(_g - {_t})


def stem(tok: str) -> str:
    if len(tok) <= 3 or tok.isdigit() or any(c.isdigit() for c in tok):
        return tok
    for suf, repl in (("ies", "y"), ("sses", "ss"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            if suf == "s" and tok.endswith("ss"):
                return tok
            return tok[: -len(suf)] + repl
    return tok


def tokenize(text: str, keep_stop: bool = False) -> list[str]:
    toks = _TOKEN.findall(text.lower())
    out: list[str] = []
    for t in toks:
        if not keep_stop and t in STOPWORDS:
            continue
        out.append(stem(t))
        if "-" in t or "/" in t or "." in t:
            # "t-gdi" -> also "t", "gdi"; "km/l" -> "km", "l"
            for part in re.split(r"[.\-/]", t):
                if part and (keep_stop or part not in STOPWORDS) and not part.isdigit():
                    out.append(stem(part))
    return out


def expand_query(text: str) -> dict[str, float]:
    """Weighted query terms: originals at 1.0, domain synonyms at 0.35."""
    weights: dict[str, float] = {}
    raw = [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]
    for t in raw:
        weights[stem(t)] = max(weights.get(stem(t), 0), 1.0)
    for t in raw:
        for s in _SYN_INDEX.get(t, ()):
            for piece in tokenize(s):
                weights.setdefault(piece, 0.35)
    return weights


def content_terms(text: str) -> list[str]:
    return sorted({t for t in tokenize(text) if len(t) > 2})
