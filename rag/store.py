"""Lightweight document ingestion and retrieval over NeighborGrid's `data/` corpus."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import re
from typing import Iterable


DATA_DIR = Path(__file__).resolve().parent.parent / "data"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in",
    "is", "it", "much", "of", "on", "or", "the", "to", "what", "when", "why",
    "with", "under", "does", "do", "can", "will", "this", "that", "there",
}


@dataclass(frozen=True)
class PolicyChunk:
    chunk_id: str
    source: str
    status: str
    text: str


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: PolicyChunk
    score: float


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [tok for tok in tokens if len(tok) > 1 and tok not in _STOPWORDS]


def _parse_text_into_chunks(text: str, filename: str) -> list[PolicyChunk]:
    blocks = re.split(r"\n\s*\n+", text.strip())
    chunks: list[PolicyChunk] = []
    for idx, block in enumerate(blocks):
        cleaned = block.strip()
        if not cleaned:
            continue
        source = filename
        status = "reference"
        header_match = re.match(
            r"^\[SOURCE:\s*([^|\]]+?)(?:\s*\|\s*STATUS:\s*([^\]]+?))?\]\s*\n?",
            cleaned,
        )
        if header_match:
            source = header_match.group(1).strip()
            if header_match.group(2):
                status = header_match.group(2).strip()
            cleaned = cleaned[header_match.end() :].strip()
        if cleaned:
            chunks.append(
                PolicyChunk(
                    chunk_id=f"{filename}:{idx}",
                    source=source,
                    status=status,
                    text=cleaned,
                )
            )
    return chunks


def load_policy_corpus(data_dir: Path = DATA_DIR) -> list[PolicyChunk]:
    """Load `.txt`, `.md`, and (if `pypdf` is installed) `.pdf` docs from `data_dir`."""
    if not data_dir.exists():
        return []

    chunks: list[PolicyChunk] = []
    for path in sorted(data_dir.iterdir()):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix in {".txt", ".md"}:
            content = path.read_text(encoding="utf-8")
            chunks.extend(_parse_text_into_chunks(content, path.name))
        elif suffix == ".pdf":
            try:
                from pypdf import PdfReader  # type: ignore[import-not-found]
            except ImportError:
                continue
            reader = PdfReader(str(path))
            for page_no, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    chunks.append(
                        PolicyChunk(
                            chunk_id=f"{path.name}:p{page_no}",
                            source=f"{path.name} (p.{page_no})",
                            status="regulatory",
                            text=page_text,
                        )
                    )
    return chunks


class PolicyRetriever:
    """In-memory TF-IDF-style lexical retriever (zero heavy ML dependencies)."""

    def __init__(self, chunks: Iterable[PolicyChunk]) -> None:
        self.chunks = list(chunks)
        self._doc_tokens: list[list[str]] = [_tokenize(c.text + " " + c.source) for c in self.chunks]
        self._idf: dict[str, float] = self._compute_idf(self._doc_tokens)

    @classmethod
    def from_data_dir(cls, data_dir: Path = DATA_DIR) -> PolicyRetriever:
        return cls(load_policy_corpus(data_dir))

    @staticmethod
    def _compute_idf(docs: list[list[str]]) -> dict[str, float]:
        n = len(docs)
        if n == 0:
            return {}
        df: dict[str, int] = {}
        for tokens in docs:
            for tok in set(tokens):
                df[tok] = df.get(tok, 0) + 1
        return {tok: math.log((n + 1.0) / (count + 1.0)) + 1.0 for tok, count in df.items()}

    def retrieve(self, query: str, top_k: int = 3) -> list[RetrievedChunk]:
        q_tokens = _tokenize(query)
        if not q_tokens or not self.chunks:
            return []

        q_weights: dict[str, float] = {}
        for tok in q_tokens:
            q_weights[tok] = q_weights.get(tok, 0.0) + self._idf.get(tok, 0.5)
        q_norm = math.sqrt(sum(w * w for w in q_weights.values())) or 1.0

        scored: list[RetrievedChunk] = []
        for chunk, d_tokens in zip(self.chunks, self._doc_tokens):
            if not d_tokens:
                continue
            d_tf: dict[str, int] = {}
            for tok in d_tokens:
                d_tf[tok] = d_tf.get(tok, 0) + 1
            d_weights = {tok: tf * self._idf.get(tok, 0.5) for tok, tf in d_tf.items()}
            dot = sum(q_weights[tok] * d_weights.get(tok, 0.0) for tok in q_weights)
            if dot <= 0.0:
                continue
            d_norm = math.sqrt(sum(w * w for w in d_weights.values())) or 1.0
            score = round(dot / (q_norm * d_norm), 4)
            scored.append(RetrievedChunk(chunk=chunk, score=score))

        scored.sort(key=lambda item: (-item.score, item.chunk.chunk_id))
        return scored[:top_k]
