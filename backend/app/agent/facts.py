"""Attribute definitions for brochure-grounded comparison tables.

Nothing here contains vehicle data. Each attribute is only a *pattern* used to pull matching lines out of
passages that retrieval returned, so every table cell traces back to brochure text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..rag.index import Hit

_POWER = r"\d{2,3}(?:\.\d+)?\s*(?:PS|bhp|hp|kW)\b(?:\s*@\s*[\d,\.\s\-–~to]+\s*rpm)?"
_TORQUE = r"\d{2,3}(?:\.\d+)?\s*(?:Nm|N\.m|N·m|kgm|kgf\.?m)\b(?:\s*@\s*[\d,\.\s\-–~to]+\s*rpm)?"
_MILEAGE = r"\d{1,2}(?:\.\d+)?\s*(?:km/?l|kmpl|km/litre|km/ltr)"


@dataclass(frozen=True)
class Attr:
    key: str
    label: str
    category: str  # performance | safety | comfort | technology | dimensions
    pattern: str
    query: str
    values: bool = False  # True: show distinct matched values (e.g. "160 PS"), False: show matching lines
    numeric: bool = False  # higher is better when comparing values

    @property
    def rx(self) -> re.Pattern[str]:
        return re.compile(self.pattern, re.I)


ATTRS: list[Attr] = [
    Attr("engine", "Engine options", "performance",
         r"\b(?:petrol|diesel|turbo|t-?gdi|gdi|mpi|crdi|smartstream|kappa|engine|displacement)\b.*(?:\d\.\d\s*l?\b|\d{3,4}\s*cc)|(?:\d\.\d\s*l|\d{3,4}\s*cc)\b.*\b(?:petrol|diesel|turbo|engine)",
         "engine type displacement petrol diesel turbo"),
    Attr("power", "Max power", "performance", _POWER, "maximum power PS bhp kW rpm", values=True, numeric=True),
    Attr("torque", "Max torque", "performance", _TORQUE, "maximum torque Nm rpm", values=True, numeric=True),
    Attr("transmission", "Transmission", "performance",
         r"\b(?:transmission|gearbox|\d[- ]?speed|dct|ivt|imt|cvt|amt|torque converter|paddle shifters?)\b",
         "transmission gearbox manual automatic DCT"),
    Attr("mileage", "Fuel efficiency", "performance", _MILEAGE, "fuel efficiency mileage kmpl ARAI", values=True, numeric=True),
    Attr("modes", "Drive & terrain modes", "performance", r"\b(?:drive modes?|terrain|sport mode|eco mode|snow|sand|mud|traction modes?)\b",
         "drive modes terrain modes sport eco"),

    Attr("airbags", "Airbags", "safety", r"\bair\s?bags?\b", "airbags SRS"),
    Attr("stability", "Stability & braking", "safety",
         r"\b(?:ESC|VSM|ABS|EBD|HAC|hill[- ]?(?:start|assist)|traction control|brake assist|disc brakes?|stability)\b",
         "ESC VSM ABS EBD hill assist disc brakes"),
    Attr("adas", "ADAS / driver assistance", "safety",
         r"\b(?:ADAS|smart ?sense|lane (?:keep|departure|follow)|collision|forward collision|cruise control|blind[- ]spot|radar|driver attention)\b",
         "ADAS SmartSense lane collision avoidance cruise"),
    Attr("cameras", "Cameras & sensors", "safety", r"\b(?:camera|parking sensors?|surround view|360|rear view monitor|blind view)\b",
         "rear camera parking sensors surround view"),
    Attr("ncap", "Crash-test rating", "safety", r"\b(?:NCAP|star rating|star safety|crash test)\b", "NCAP star rating crash test"),
    Attr("isofix", "Child-seat anchors", "safety", r"\b(?:isofix|child (?:seat|lock|safety))\b", "ISOFIX child seat anchor"),

    Attr("seating", "Seating", "comfort", r"\b(?:\d[- ]?seater|seating capacity|captain|bench|2nd row|second row|3rd row|third row|row seats?)\b",
         "seating capacity seater captain seats third row"),
    Attr("sunroof", "Sunroof", "comfort", r"\b(?:sunroof|moonroof|panoramic)\b", "sunroof panoramic"),
    Attr("seat_comfort", "Seat comfort", "comfort",
         r"\b(?:ventilated|heated|power(?:ed)? (?:driver )?seat|memory seat|lumbar|leather(?:ette)?|armrest|headrest)\b",
         "ventilated seats leather power driver seat lumbar"),
    Attr("climate", "Climate control", "comfort", r"\b(?:climate control|automatic (?:air|temperature)|rear a/?c|ac vents?|air purifier|air[- ]con)\b",
         "climate control rear AC vents air purifier"),
    Attr("boot", "Boot space", "comfort", r"\b(?:boot|luggage|cargo)\b", "boot space luggage litres"),

    Attr("infotainment", "Infotainment display", "technology",
         r"\b(?:touch ?screen|infotainment|display|HD screen|navigation)\b.*|\d{1,2}(?:\.\d+)?\s*(?:cm|inch|\"|”)",
         "infotainment touchscreen display navigation"),
    Attr("connectivity", "Connectivity", "technology",
         r"\b(?:carplay|android auto|bluelink|connected|wireless|OTA|bluetooth|voice recognition|telematics)\b",
         "Apple CarPlay Android Auto Bluelink connected wireless"),
    Attr("cluster", "Instrument cluster", "technology", r"\b(?:instrument cluster|digital cluster|TFT|head[- ]?up|supervision|MID)\b",
         "digital instrument cluster TFT"),
    Attr("audio", "Audio", "technology", r"\b(?:bose|speakers?|subwoofer|tweeters?|audio system|sound system)\b", "audio system speakers Bose"),
    Attr("charging", "Charging & ports", "technology", r"\b(?:wireless charg\w*|usb|type-?c|charger|12v)\b", "wireless charging USB Type-C"),

    Attr("dimensions", "Dimensions", "dimensions",
         r"\b(?:overall )?(?:length|width|height|wheelbase|ground clearance|turning radius)\b.*\d", "length width height wheelbase ground clearance"),
]

CATEGORIES = {
    "performance": "Engine & performance",
    "safety": "Safety",
    "comfort": "Comfort & convenience",
    "technology": "Technology",
    "dimensions": "Dimensions",
}

ASPECT_WORDS = {
    "performance": r"engine|performance|power|torque|mileage|fuel|transmission|gearbox|speed|accelerat|turbo|diesel|petrol|powertrain|drive|efficien|bhp|ps\b|nm\b",
    "safety": r"safe|airbag|adas|ncap|abs\b|esc\b|brak|camera|isofix|crash|protect|collision|child|kids?|children",
    "comfort": r"comfort|seat|space|sunroof|ventilat|boot|climate|ac\b|interior|cabin|legroom|rear|luggage|capacity|convenien|family",
    "technology": r"tech|infotainment|screen|display|connect|bluelink|carplay|android|audio|bose|cluster|wireless|speaker",
    "dimensions": r"dimension|size|length|width|wheelbase|clearance|compact|turning",
}

_TITLE_RX = re.compile(r"^(?:Variant feature matrix|Specification table)")


_YESNO = re.compile(r"^(.+?) — (.+)$")


def matrix_as_availability(line: str) -> str | None:
    """'Sunroof — Prestige: No; Platinum: Yes' -> 'Sunroof — available on Platinum'. None when it isn't a Yes/No row."""
    m = _YESNO.match(line)
    if not m:
        return None
    pairs = [p.split(": ", 1) for p in m.group(2).split("; ") if ": " in p]
    if not pairs or not all(v.strip() in ("Yes", "No", "Optional") for _, v in pairs):
        return None
    yes = [k for k, v in pairs if v.strip() == "Yes"]
    opt = [k for k, v in pairs if v.strip() == "Optional"]
    if not yes and not opt:
        return f"{m.group(1)} — not available on any listed variant"
    if len(yes) == len(pairs):
        return f"{m.group(1)} — all variants"
    out = f"{m.group(1)} — {', '.join(yes)}" if yes else f"{m.group(1)}"
    if opt:
        out += f" (optional: {', '.join(opt)})"
    return out


def hit_lines(hit: Hit, raw: bool = False) -> list[str]:
    out = []
    for ln in hit.text.splitlines():
        ln = ln.strip().lstrip("-• ").strip()
        if ln and not _TITLE_RX.match(ln):
            out.append(ln if raw else (matrix_as_availability(ln) or ln))
    return out


def table_columns(hit: Hit) -> list[str]:
    first = hit.text.splitlines()[0] if hit.text else ""
    if "columns:" in first:
        return [c.strip() for c in first.split("columns:", 1)[1].split(",") if c.strip()]
    return []


def trim(s: str, n: int = 150) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def first_number(s: str) -> float | None:
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None
