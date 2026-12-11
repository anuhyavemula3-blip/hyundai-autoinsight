"""Hyundai model names used to label brochures and to detect which vehicles a question is about.

This is a *naming* catalog only. It holds no specifications: every factual claim the assistant makes
must come from an uploaded brochure.
"""
from __future__ import annotations

import re

# canonical name -> regex aliases (case-insensitive, matched on word boundaries)
MODELS: dict[str, list[str]] = {
    "Alcazar": [r"alc[a]?zar"],
    "Creta": [r"creta(?!\s*electric)(?!\s*n[\s-]*line)"],
    "Creta N Line": [r"creta\s*n[\s-]*line"],
    "Creta Electric": [r"creta\s*electric"],
    "i20": [r"i[\s-]?20(?!\s*n[\s-]*line)"],
    "i20 N Line": [r"i[\s-]?20\s*n[\s-]*line"],
    "Aura": [r"aura"],
    "Grand i10 Nios": [r"(?:grand\s*)?i[\s-]?10\s*nios", r"\bnios\b"],
    "Venue": [r"venue(?!\s*n[\s-]*line)"],
    "Venue N Line": [r"venue\s*n[\s-]*line"],
    "Verna": [r"verna"],
    "Exter": [r"exter"],
    "Tucson": [r"tucson"],
    "Ioniq 5": [r"ioniq\s*5"],
    "Santro": [r"santro"],
    "Kona Electric": [r"kona"],
    "Elantra": [r"elantra"],
}

_COMPILED = {
    name: [re.compile(rf"(?<![a-z0-9]){a}(?![a-z0-9])", re.I) for a in aliases] for name, aliases in MODELS.items()
}

# Variant (trim) names we recognise across Hyundai India brochures. Brochure tables add to this at ingest time.
KNOWN_VARIANTS = [
    "Executive", "Prestige", "Platinum", "Signature", "Accent", "Adventure",
    "Era", "Magna", "Sportz", "Asta", "Asta (O)", "Corporate", "Executive (O)", "Prestige (O)",
    "Platinum (O)", "Signature (O)", "E", "EX", "S", "S(O)", "SX", "SX(O)", "SX Tech", "SX(O) Turbo",
    "HTE", "HTK", "HTK+", "HTX", "HTX+", "N6", "N8",
]


def canonical(name: str) -> str | None:
    n = name.strip()
    if not n:
        return None
    for model, pats in _COMPILED.items():
        if any(p.search(n) for p in pats):
            return model
    return None


def find_models(text: str) -> dict[str, int]:
    """Count mentions of each catalog model in text. 'Creta N Line' does not also count as 'Creta'."""
    hits: dict[str, int] = {}
    for model, pats in _COMPILED.items():
        n = sum(len(p.findall(text)) for p in pats)
        if n:
            hits[model] = n
    return hits


def detect_model(filename: str, text: str) -> str:
    """Best guess of the vehicle a brochure is about: filename wins, otherwise most-mentioned in the opening pages."""
    from_name = find_models(filename.replace("_", " ").replace("-", " "))
    if from_name:
        return max(from_name, key=from_name.get)
    counts = find_models(text)
    if counts:
        return max(counts, key=counts.get)
    return ""


def mentioned_models(question: str, library_models: list[str]) -> list[str]:
    """Models named in a question, in order of appearance. Includes library model names the catalog doesn't know."""
    found: list[tuple[int, str]] = []
    for model, pats in _COMPILED.items():
        pos = [m.start() for p in pats for m in p.finditer(question)]
        if pos:
            found.append((min(pos), model))
    for m in library_models:
        if m and m not in {f for _, f in found}:
            mm = re.search(rf"(?<![a-z0-9]){re.escape(m)}(?![a-z0-9])", question, re.I)
            if mm:
                found.append((mm.start(), m))
    found.sort()
    return [m for _, m in found]
