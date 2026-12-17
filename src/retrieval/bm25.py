from __future__ import annotations

import pickle
import re
from pathlib import Path
from typing import Any
import numpy as np
from rank_bm25 import BM25Okapi


def tokenize(text: str) -> list[str]:
    """Consistent alphanumeric lowercase tokenizer used for both BM25 indexing and querying."""
    return re.findall(r"\b[a-zA-Z0-9]+\b", text.lower())


class BM25Retriever:
    """Sparse lexical retriever backed by BM25Okapi."""

    def __init__(self, index_path: Path):
        self.index_path = Path(index_path)
        self.bm25: BM25Okapi | None = None

    def build(self, chunks: list[dict[str, Any]]) -> None:
        if not chunks:
            self.bm25 = None
            if self.index_path.exists():
                self.index_path.unlink()
            return
        tokenized_corpus = [tokenize(c["text"]) for c in chunks]
        self.bm25 = BM25Okapi(tokenized_corpus)
        self.save()

    def save(self) -> None:
        if self.bm25 is None:
            return
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.index_path, "wb") as f:
            pickle.dump(self.bm25, f)

    def load(self) -> bool:
        if not self.index_path.exists():
            self.bm25 = None
            return False
        with open(self.index_path, "rb") as f:
            self.bm25 = pickle.load(f)
        return True

    def retrieve(
        self,
        query: str,
        chunks: list[dict[str, Any]],
        top_k: int = 10,
        allowed_doc_ids: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        if not chunks:
            return []
        if self.bm25 is None and not self.load():
            self.build(chunks)
        if self.bm25 is None:
            return []

        scores = self.bm25.get_scores(tokenize(query))
        if allowed_doc_ids is not None:
            masked = np.full(len(chunks), -np.inf, dtype=float)
            for idx, ch in enumerate(chunks):
                if ch["document_id"] in allowed_doc_ids:
                    masked[idx] = scores[idx]
            valid_indices = [int(i) for i in np.argsort(masked)[::-1] if np.isfinite(masked[i])][:top_k]
        else:
            k = min(top_k, len(chunks))
            valid_indices = [int(i) for i in np.argsort(scores)[::-1][:k]]

        results: list[dict[str, Any]] = []
        for rank, idx in enumerate(valid_indices, start=1):
            chunk = chunks[idx]
            results.append(
                {
                    "rank": rank,
                    "chunk_index": int(idx),
                    "chunk_id": chunk["chunk_id"],
                    "document_id": chunk["document_id"],
                    "source_file": chunk["source_file"],
                    "page_number": int(chunk["page_number"]),
                    "score": float(scores[idx]),
                    "text": chunk["text"],
                }
            )
        return results
