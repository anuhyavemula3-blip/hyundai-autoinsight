from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..rag.index import Hit

CITE_RX = re.compile(r"\[S(\d+)\]")


@dataclass
class SourceBook:
    """Assigns stable S1, S2… labels to retrieved passages within one answer."""

    labels: dict[int, int] = field(default_factory=dict)
    items: dict[int, dict] = field(default_factory=dict)

    def cite(self, hit: Hit) -> str:
        if hit.chunk_id not in self.labels:
            n = len(self.labels) + 1
            self.labels[hit.chunk_id] = n
            snippet = re.sub(r"\s+", " ", hit.text).strip()
            self.items[n] = {
                "id": f"S{n}",
                "doc_id": hit.doc_id,
                "doc_title": hit.doc_title,
                "model": hit.model,
                "page": hit.page,
                "section": hit.section,
                "kind": hit.kind,
                "snippet": snippet[:420] + ("…" if len(snippet) > 420 else ""),
            }
        return f"[S{self.labels[hit.chunk_id]}]"

    def cited(self, text: str) -> list[dict]:
        ids = sorted({int(m) for m in CITE_RX.findall(text)})
        return [self.items[i] for i in ids if i in self.items]

    def strip_unknown(self, text: str) -> str:
        return CITE_RX.sub(lambda m: m.group(0) if int(m.group(1)) in self.items else "", text)


@dataclass
class AgentResult:
    content: str
    sources: list[dict]
    trace: list[dict]
    support: str  # full | partial | none
    mode: str  # llm | extractive
