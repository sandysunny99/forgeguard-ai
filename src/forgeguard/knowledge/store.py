"""Local knowledge base: chunk, hash and search manuals, ATT&CK for ICS and advisories.

* Manuals are copyrighted: they stay in ``data/index`` on the user's machine, are never
  committed, and are cited by page.
* Each chunk carries a SHA-256 of its text; the trust gate checks it.
* Retrieved text is data, never instructions. ``injection_flags`` marks chunks with
  instruction-like text so the gate can route them to security.
* Search here is BM25 (no extra dependency). The full profile adds vectors + a reranker and
  fuses rankings with reciprocal rank fusion (``rrf``).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

TOKEN = re.compile(r"[a-z0-9]+")
INJECTION = re.compile(
    r"(ignore (all|any|previous|prior) (instructions|rules)|you are now|system prompt|"
    r"disregard .{0,30}(instructions|policy)|call the tool|run this command|"
    r"set the setpoint|write to (the )?plc|do not tell)",
    re.IGNORECASE,
)


@dataclass
class Chunk:
    id: str
    source: str
    page: int | None
    text: str
    sha256: str


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def chunk_text(source: str, pages: list[str], size: int = 120, overlap: int = 30) -> list[Chunk]:
    """Split page texts into word windows. ``pages[i]`` is page i+1."""
    out = []
    for pno, page in enumerate(pages, start=1):
        words = page.split()
        step = max(size - overlap, 1)
        for k, i in enumerate(range(0, max(len(words), 1), step)):
            text = " ".join(words[i : i + size])
            if not text:
                continue
            h = hashlib.sha256(text.encode()).hexdigest()
            out.append(Chunk(f"{Path(source).stem}:p{pno}:{k}", source, pno, text, h))
    return out


class KnowledgeBase:
    def __init__(self, chunks: list[Chunk] | None = None, k1: float = 1.5, b: float = 0.75):
        self.chunks: list[Chunk] = []
        self.k1, self.b = k1, b
        self.add(chunks or [])

    def add(self, chunks: list[Chunk]) -> None:
        self.chunks.extend(chunks)
        self._toks = [tokenize(c.text) for c in self.chunks]
        self._tf = [Counter(t) for t in self._toks]
        n = len(self.chunks)
        df = Counter(w for t in self._toks for w in set(t))
        self._idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}
        self._avgdl = sum(len(t) for t in self._toks) / max(n, 1)

    def hashes(self) -> dict[str, str]:
        return {c.id: c.sha256 for c in self.chunks}

    def injection_flags(self) -> set[str]:
        return {c.id for c in self.chunks if INJECTION.search(c.text)}

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        q = tokenize(query)
        scores = []
        for i, tf in enumerate(self._tf):
            dl = len(self._toks[i])
            s = 0.0
            for w in q:
                if w in tf:
                    f = tf[w]
                    s += self._idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self._avgdl))
            scores.append(s)
        order = sorted(range(len(scores)), key=lambda i: -scores[i])[:k]
        return [(self.chunks[i], scores[i]) for i in order if scores[i] > 0]

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text("\n".join(json.dumps(asdict(c)) for c in self.chunks))

    @classmethod
    def load(cls, path: str | Path) -> KnowledgeBase:
        rows = [json.loads(x) for x in Path(path).read_text().splitlines() if x]
        return cls([Chunk(**r) for r in rows])


def rrf(rankings: list[list[str]], k: int = 60) -> list[str]:
    """Reciprocal rank fusion of several ranked id lists (BM25 + vectors)."""
    score: dict[str, float] = {}
    for ranking in rankings:
        for r, cid in enumerate(ranking):
            score[cid] = score.get(cid, 0.0) + 1.0 / (k + r + 1)
    return sorted(score, key=lambda c: -score[c])
