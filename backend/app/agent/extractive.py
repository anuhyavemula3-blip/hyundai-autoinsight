"""Grounded agent that works with no LLM key.

It plans (intent + vehicles + aspects), retrieves per vehicle, and assembles tables whose every cell is text lifted
from a retrieved brochure passage with a citation. Anything it can't find is reported as not stated, never guessed.
"""
from __future__ import annotations

import re

from ..rag import catalog
from ..rag.index import Hit, UserIndex
from ..rag.text import content_terms
from .facts import ASPECT_WORDS, ATTRS, CATEGORIES, Attr, first_number, hit_lines, table_columns, trim
from .types import AgentResult, SourceBook

NOT_STATED = "Not stated in the uploaded brochures"
_NOISE_TERMS = {"variant", "feature", "compare", "difference", "list", "full", "detail", "full", "all", "between", "one", "better", "best"}


# ---------- planning -----------------------------------------------------------------------------------------------

def classify(q: str, models: list[str]) -> str:
    ql = q.lower()
    if re.search(
        r"\b(recommend|suggest|should i (?:buy|get|choose|pick|go)|which (?:one|car|suv|sedan|hatch\w*|is best|should)|best for|"
        r"choose between|pick between|decide between|help me (?:choose|decide|pick)|looking for|i need|i want|my family|for my|worth)\b",
        ql,
    ):
        return "recommend"
    if len(models) >= 2:
        return "compare"
    if re.search(r"\b(variants?|trims?|grades?)\b", ql):
        return "variants"
    if re.search(r"\b(vs\.?|versus|compare|comparison|difference|differ|better than)\b", ql):
        return "compare" if len(models) >= 2 else "variants"
    if models and re.search(r"\b(features?|equipment|specs?|specifications?|list|offers?|includes?|highlights|what (?:does|do))\b", ql):
        return "features"
    return "lookup"


def _explicit_aspects(q: str) -> bool:
    return any(re.search(rx, q.lower()) for rx in ASPECT_WORDS.values())


def aspects_in(q: str, default_all: bool = True) -> list[str]:
    found = [k for k, rx in ASPECT_WORDS.items() if re.search(rx, q.lower())]
    found = [k for k in found if k != "dimensions"] + (["dimensions"] if "dimensions" in found else [])
    if found:
        return found
    return ["performance", "safety", "comfort", "technology"] if default_all else []


# ---------- evidence helpers ---------------------------------------------------------------------------------------

class Researcher:
    def __init__(self, idx: UserIndex, book: SourceBook, trace: list[dict]):
        self.idx, self.book, self.trace = idx, book, trace
        self._cache: dict[tuple, list[Hit]] = {}

    def hits(self, query: str, model: str | None, k: int = 10, kinds: set[str] | None = None) -> list[Hit]:
        key = (query, model, k, tuple(sorted(kinds)) if kinds else None)
        if key not in self._cache:
            res = self.idx.search(query, top_k=k, models=[model] if model else None, kinds=kinds)
            self._cache[key] = res.hits
            self.trace.append(
                {"step": "retrieve", "query": query, "model": model, "found": len(res.hits), "coverage": round(res.coverage, 2)}
            )
        return self._cache[key]

    def attr_lines(self, model: str, attr: Attr, extra: str = "") -> list[tuple[str, Hit]]:
        seen: set[str] = set()
        out: list[tuple[str, Hit]] = []
        pool = self.hits(f"{model} {attr.query} {extra}".strip(), model, 10)
        pool = pool + [h for h in self.hits(f"{CATEGORIES[attr.category]} {model}", model, 12) if h not in pool]
        if attr.key == "engine":
            pool += [h for h in self.hits(f"{model} specifications max power torque transmission", model, 6) if h not in pool]
        rx = attr.rx
        if attr.key == "engine":
            # Powertrain names live in the spec table's column headers.
            for h in pool:
                cols = table_columns(h)
                if cols and h.text.startswith("Specification table") and re.search(r"power|torque", h.text, re.I):
                    out.append(("Powertrains: " + ", ".join(cols), h))
                    break
        for h in pool:
            for ln in hit_lines(h):
                if attr.key == "engine" and re.match(r"^(?:max(?:imum)?\s+)?(?:power|torque)|^transmission|^fuel eff", ln, re.I):
                    continue
                if rx.search(ln) and ln.casefold() not in seen:
                    seen.add(ln.casefold())
                    out.append((ln, h))
        return out

    def cell(self, model: str, attr: Attr) -> tuple[str, float | None, bool]:
        """(markdown cell text, numeric value for comparisons, found)"""
        lines = self.attr_lines(model, attr)
        if not lines:
            return f"_{NOT_STATED}_", None, False
        if attr.values:
            items: list[str] = []
            src: Hit | None = None
            for ln, h in lines:
                pairs = ln.split(" — ", 1)[1].split("; ") if " — " in ln else []
                found_pairs = []
                for p in pairs:
                    if ": " in p:
                        k, v = p.split(": ", 1)
                        m = attr.rx.search(v)
                        if m:
                            found_pairs.append(f"{re.sub(chr(32) + '+', chr(32), m.group(0)).strip()} ({k.strip()})")
                cand = found_pairs or [re.sub(r"\s+", " ", m.group(0)).strip() for m in attr.rx.finditer(ln)]
                for v in cand:
                    if v.casefold() not in {x.casefold() for x in items}:
                        items.append(v)
                        src = src or h
            if items:
                num = max((first_number(v) or 0 for v in items), default=None)
                return "<br>".join(items[:5]) + " " + self.book.cite(src), num, True  # type: ignore[arg-type]
        parts = []
        for ln, h in lines[:2]:
            parts.append(self._fmt_line(ln, attr) + " " + self.book.cite(h))
        return "<br>".join(parts), None, True

    @staticmethod
    def _fmt_line(ln: str, attr: Attr) -> str:
        """'Transmission — Petrol: 6MT; Diesel: 6AT' -> '6MT (Petrol)<br>6AT (Diesel)' when the row *is* the attribute."""
        if " — " in ln:
            label, rest = ln.split(" — ", 1)
            pairs = [p.split(": ", 1) for p in rest.split("; ") if ": " in p]
            if pairs and (attr.rx.search(label) or label.lower() in attr.label.lower()):
                return "<br>".join(f"{v.strip()} ({k.strip()})" for k, v in pairs[:5])
        return trim(ln, 130)


def md_table(header: list[str], rows: list[list[str]]) -> str:
    esc = lambda s: s.replace("|", "\\|").replace("\n", " ")  # noqa: E731
    out = ["| " + " | ".join(esc(h) for h in header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(c if "<br>" in c else esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


# ---------- answer builders ----------------------------------------------------------------------------------------

def build_compare(r: Researcher, models: list[str], aspects: list[str]) -> tuple[str, int, int]:
    blocks, found, total = [], 0, 0
    for cat in aspects:
        attrs = [a for a in ATTRS if a.category == cat]
        rows = []
        for a in attrs:
            cells, nums = [], []
            for m in models:
                text, num, ok = r.cell(m, a)
                cells.append(text)
                nums.append(num)
            if all(c.startswith("_Not stated") for c in cells):
                continue  # attribute absent from every brochure: not a gap worth a row
            total += len(models)
            found += sum(1 for c in cells if not c.startswith("_Not stated"))
            label = f"**{a.label}**"
            if a.numeric and sum(n is not None for n in nums) >= 2 and len({n for n in nums if n is not None}) > 1:
                top = max(n for n in nums if n is not None)
                cells = [c + (" ✓ highest" if n == top else "") for c, n in zip(cells, nums)]
            rows.append([label] + cells)
        if rows:
            blocks.append(f"### {CATEGORIES[cat]}\n\n" + md_table(["", *models], rows))
    return "\n\n".join(blocks), found, total


def _toks(s: str) -> set[str]:
    return set(content_terms(s))


def build_features(r: Researcher, model: str, aspects: list[str]) -> tuple[str, int]:
    out, n_found = [], 0
    for cat in aspects:
        bullets: list[list] = []  # [text, hit, tokens, variants]
        seen: set[str] = set()
        for a in [a for a in ATTRS if a.category == cat]:
            for ln, h in r.attr_lines(model, a)[:4]:
                k = ln.casefold()
                if k in seen:
                    continue
                seen.add(k)
                avail = re.match(r"^(.+?) — ((?:all variants)|(?:not available.*)|(?:[^:]+))$", ln)
                if avail and ": " not in ln:
                    label, where = avail.group(1), avail.group(2)
                    lt = _toks(label)
                    host = next((b for b in bullets if lt and len(lt & b[2]) / len(lt) >= 0.8), None)
                    if host is not None:
                        host[3] = where
                        continue
                bullets.append([trim(ln, 170), h, _toks(ln), ""])
        lines = []
        for text, h, _, where in bullets[:12]:
            tail = f" — variants: {where}" if where else ""
            lines.append(f"- {text}{tail} {r.book.cite(h)}")
        if lines:
            n_found += len(lines)
            out.append(f"### {CATEGORIES[cat]}\n\n" + "\n".join(lines))
    return "\n\n".join(out), n_found


_ROW = re.compile(r"^(.+?) — (.+)$")


def _parse_matrix_rows(hit: Hit) -> list[tuple[str, dict[str, str]]]:
    rows = []
    for ln in hit_lines(hit, raw=True):
        m = _ROW.match(ln)
        if not m:
            continue
        pairs = {}
        for part in m.group(2).split("; "):
            if ": " in part:
                k, v = part.split(": ", 1)
                pairs[k.strip()] = v.strip()
        if pairs:
            rows.append((m.group(1).strip(), pairs))
    return rows


def build_variants(r: Researcher, model: str, q: str, library_variants: list[str]) -> tuple[str, int]:
    hits = r.hits(f"{model} variant feature matrix {q}", model, 14, kinds={"table"})
    hits = [h for h in hits if h.text.startswith("Variant feature matrix")] or [
        h for h in r.hits(f"{model} variants {q}", model, 12) if "Variant feature matrix" in h.text
    ]
    if not hits:
        return "", 0
    named = [v for v in library_variants if re.search(rf"(?<![A-Za-z0-9]){re.escape(v)}(?![A-Za-z0-9])", q, re.I)]
    terms = {t for t in content_terms(q) if t not in _NOISE_TERMS} - {t.lower() for t in library_variants} - {model.lower()}
    cols: list[str] = []
    rows: list[tuple[str, dict[str, str], Hit]] = []
    for h in hits:
        for label, pairs in _parse_matrix_rows(h):
            rows.append((label, pairs, h))
            for v in pairs:
                if v not in cols:
                    cols.append(v)
    if len(named) >= 2:
        sel = [c for c in cols if c.casefold() in {n.casefold() for n in named}]
        cols = sel or cols
    if not rows:
        return "", 0

    def relevant(label: str) -> bool:
        lt = set(content_terms(label))
        return bool(lt & terms) or any(t in label.lower() for t in terms)

    asked = [x for x in rows if terms and relevant(x[0])]
    chosen = asked or [x for x in rows if len({p.get(c, "") for c in cols for p in [x[1]]}) > 1]
    seen, final = set(), []
    for label, pairs, h in chosen:
        if label.casefold() in seen:
            continue
        seen.add(label.casefold())
        final.append([f"{label} {r.book.cite(h)}"] + [pairs.get(c, "–") for c in cols])
    if not final:
        return "", 0
    heading = (
        "### Matching features by variant" if asked else "### What changes between variants"
    )
    note = "" if asked else "\n\nShowing only features that differ across variants."
    return f"{heading}\n\n" + md_table(["Feature", *cols], final[:24]) + note, len(final)


REQUIREMENTS: list[tuple[str, str, list[str]]] = [
    # (regex, label, attr keys)
    (r"family|kids?|children|space|spacious|3rd row|third row|7[- ]?seat|six|seven|large", "Family space & seating", ["seating", "boot", "climate"]),
    (r"safe|safety|child|kids?|protect|ncap", "Safety", ["airbags", "stability", "adas", "ncap", "isofix"]),
    (r"city|urban|traffic|commut|daily|parking|maneuver|manoeuv", "City driving ease", ["transmission", "cameras", "dimensions"]),
    (r"highway|long|touring|trip|cruise|road ?trip", "Highway & touring", ["power", "torque", "adas", "seat_comfort"]),
    (r"mileage|economy|fuel|running cost|efficien|save", "Fuel efficiency", ["mileage"]),
    (r"perform|sport|fun|power|quick|fast|turbo|drive", "Performance", ["power", "torque", "engine", "modes"]),
    (r"tech|connect|screen|infotainment|feature|gadget|bluelink|carplay", "Technology", ["infotainment", "connectivity", "cluster", "audio"]),
    (r"comfort|luxur|premium|sunroof|ventilat|relax", "Comfort", ["seat_comfort", "sunroof", "climate"]),
    (r"automatic|auto\b|dct|ivt|easy", "Automatic gearbox", ["transmission"]),
]


def build_recommendation(r: Researcher, models: list[str], q: str) -> tuple[str, int, int]:
    reqs = [(label, keys) for rx, label, keys in REQUIREMENTS if re.search(rx, q.lower())]
    if not reqs:
        reqs = [("Safety", ["airbags", "stability", "adas"]), ("Comfort", ["seat_comfort", "climate", "sunroof"]),
                ("Technology", ["infotainment", "connectivity"]), ("Performance", ["power", "torque", "mileage"])]
    amap = {a.key: a for a in ATTRS}
    score = {m: 0.0 for m in models}
    rows, found, total = [], 0, 0
    for label, keys in reqs:
        cells = {m: [] for m in models}
        for k in keys:
            a = amap[k]
            res = {m: r.cell(m, a) for m in models}
            nums = [v[1] for v in res.values() if v[1] is not None]
            for m, (text, num, ok) in res.items():
                total += 1
                if not ok:
                    continue
                found += 1
                score[m] += 1
                if a.numeric and num is not None and len(nums) >= 2 and num == max(nums) and len(set(nums)) > 1:
                    score[m] += 0.5
                    text += " ✓ highest"
                cells[m].append(text if text.lower().startswith(a.label.lower()) else f"{a.label}: {text}")
        rows.append([f"**{label}**"] + ["<br>".join(cells[m]) if cells[m] else f"_{NOT_STATED}_" for m in models])
    ranked = sorted(models, key=lambda m: -score[m])
    table = md_table(["Your need", *models], rows)
    if len(ranked) >= 2 and score[ranked[0]] > score[ranked[1]]:
        lead = (
            f"**Best-supported fit: {ranked[0]}.** On the needs you described, the brochures document more matching "
            f"detail for the {ranked[0]} than for the {ranked[1]}."
        )
    elif len(ranked) >= 2:
        lead = "**It is close on paper.** The brochures document a similar level of detail for both models on your needs."
    else:
        lead = f"Here is what the brochures say about the {ranked[0]} against your needs."
    caveat = (
        "\n\nThis ranking counts what the brochures *document*; it is not a test-drive verdict. "
        "Brochures usually omit price, running costs and ride quality, so check those separately."
    )
    follow = "\n\nTell me your budget band, typical passengers, and city vs highway split and I can narrow this further."
    return f"{lead}\n\n### How each model fits your needs\n\n{table}{caveat}{follow}", found, total


def build_lookup(r: Researcher, q: str, models: list[str]) -> tuple[str, str]:
    hits: list[Hit] = []
    for m in models or [None]:  # type: ignore[list-item]
        hits += r.hits(q, m, 5)
    if not hits:
        return "", "none"
    from ..rag.text import tokenize

    names = set(tokenize(" ".join(models + list(r.idx.models))))
    terms = [t for t in content_terms(q) if t not in names and t not in _NOISE_TERMS]
    blob = set(tokenize(" ".join(h.text for h in hits[:4])))
    cov = (sum(1 for t in terms if t in blob) / len(terms)) if terms else 1.0
    support = "full" if cov >= 0.75 else "partial" if cov >= 0.5 else "none"
    if support == "none":
        return "", "none"
    lines = []
    for h in hits[:6]:
        body = [ln for ln in hit_lines(h) if set(tokenize(ln)) & set(terms)]
        if body:
            lines.append(f"- {trim(' '.join(body[:2]), 260)} {r.book.cite(h)}")
    if not lines:
        return "", "none"
    lines = lines[:4]
    return "These are the passages in your brochures that best match the question:\n\n" + "\n".join(lines), support


# ---------- entry point --------------------------------------------------------------------------------------------

def answer(idx: UserIndex, question: str, history: list[dict], library_variants: list[str]) -> AgentResult:
    book, trace = SourceBook(), []
    r = Researcher(idx, book, trace)

    if not idx.entries:
        return AgentResult(
            "There are no processed brochures in your library yet. Upload a Hyundai brochure PDF in **Library** and I'll answer from it.",
            [], [{"step": "library", "documents": 0}], "none", "extractive",
        )

    models = catalog.mentioned_models(question, idx.models)
    carried = False
    if not models:
        for m in reversed([h for h in history if h["role"] == "user"][-3:]):
            prev = catalog.mentioned_models(m["content"], idx.models)
            if prev:
                models, carried = prev, True
                break
    intent = classify(question, models)
    aspects = aspects_in(question)
    trace.append({"step": "plan", "intent": intent, "models": models, "aspects": aspects, "carried_context": carried})

    missing = [m for m in models if m not in idx.models]
    present = [m for m in models if m in idx.models]
    notes = ""
    if missing:
        notes = (
            f"\n\n> **No brochure uploaded for the {', '.join(missing)}.** "
            "I can't state anything about it. Upload its brochure in Library and ask again."
        )
    if models and not present:
        return AgentResult(
            f"I don't have a brochure for the {', '.join(missing)} in your library, so I can't answer from it." + notes.replace("\n\n> ", "\n\n"),
            [], trace, "none", "extractive",
        )
    models = present

    body, support = "", "none"
    if intent == "recommend":
        cands = models if len(models) >= 2 else list(idx.models)[:4]
        if len(models) == 1:
            cands = models
        body, f, t = build_recommendation(r, cands, question)
        support = "none" if f == 0 else "full" if f / max(t, 1) > 0.7 else "partial"
        if f == 0:
            body = ""
    elif intent == "compare":
        body, f, t = build_compare(r, models, aspects)
        support = "none" if f == 0 else "full" if f / max(t, 1) > 0.75 else "partial"
        if body:
            names = " and ".join(models) if len(models) == 2 else ", ".join(models)
            body = f"Here is how the {names} compare, using only your brochures.\n\n" + body
            if "_Not stated" in body:
                body += "\n\nCells marked *not stated* are missing from the uploaded brochures, so I haven't filled them in."
    elif intent == "variants":
        model = models[0] if models else (idx.models[0] if len(idx.models) == 1 else "")
        if model:
            body, n = build_variants(r, model, question, library_variants)
            support = "full" if n else "none"
            if body:
                body = f"Variant differences for the {model}, from its brochure.\n\n" + body
            else:
                body, ok = "", False
                eng, n2 = build_features(r, model, ["performance"])
                if n2:
                    body = (
                        f"The {model} brochure doesn't include a variant-by-feature table I could read, so I can't say which "
                        f"variant gets which feature. This is what it states about powertrains:\n\n{eng}"
                    )
                    support = "partial"
        else:
            body = "Which model's variants should I look at? Name the vehicle, for example “Alcazar variants”."
            support = "none"
    elif intent == "features":
        model = models[0]
        asp = aspects if _explicit_aspects(question) else ["performance", "safety", "comfort", "technology"]
        body, n = build_features(r, model, asp)
        support = "none" if n == 0 else "full" if n >= 8 else "partial"
        if body:
            body = f"Feature list for the {model}, taken from its brochure.\n\n" + body
    else:
        body, support = build_lookup(r, question, models)

    if not body:
        scope = f" for the {', '.join(models)}" if models else ""
        body = (
            f"I can't find this{scope} in your uploaded brochures, so I won't guess. "
            "The brochures may not cover it, for example price, on-road costs or availability, which brochures often omit."
        )
        support = "none"
    body += notes
    sources = book.cited(body)
    return AgentResult(body, sources, trace, support, "extractive")
