from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer


class DenseRetriever:
    """Dense semantic retriever backed by SentenceTransformers + FAISS IndexFlatIP."""

    def __init__(self, index_path: Path, model_name: str = "BAAI/bge-small-en-v1.5"):
        self.index_path = Path(index_path)
        self.model_name = model_name
        self._model: SentenceTransformer | None = None
        self.index: faiss.Index | None = None

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            # On HF ZeroGPU, FastAPI runs outside @spaces.GPU so PyTorch must stay on CPU
            device = "cpu" if ("spaces" in sys.modules or os.environ.get("SPACE_ID")) else None
            self._model = SentenceTransformer(self.model_name, device=device)
        return self._model

    def encode_texts(self, texts: list[str]) -> np.ndarray:
        embeddings = self.model.encode(
            texts,
            batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return embeddings.astype("float32")

    def build(self, chunks: list[dict[str, Any]]) -> None:
        if not chunks:
            self.index = None
            if self.index_path.exists():
                self.index_path.unlink()
            return
        embeddings = self.encode_texts([c["text"] for c in chunks])
        dim = int(embeddings.shape[1])
        index = faiss.IndexFlatIP(dim)
        index.add(embeddings)
        self.index = index
        self.save()

    def add_chunks(self, new_chunks: list[dict[str, Any]]) -> None:
        """Incrementally append new chunk embeddings without re-encoding existing corpus."""
        if not new_chunks:
            return
        if self.index is None and not self.load():
            self.build(new_chunks)
            return
        assert self.index is not None
        embeddings = self.encode_texts([c["text"] for c in new_chunks])
        self.index.add(embeddings)
        self.save()

    def remove_indices_and_save(
        self,
        keep_indices: list[int],
        remaining_chunks: list[dict[str, Any]],
        expected_old_total: int,
    ) -> None:
        """Drop deleted chunk vectors from FAISS without re-encoding remaining chunks."""
        if not remaining_chunks:
            self.index = None
            if self.index_path.exists():
                self.index_path.unlink()
            return
        if (
            (self.index is not None or self.load())
            and self.index is not None
            and self.index.ntotal == expected_old_total
            and len(keep_indices) == len(remaining_chunks)
        ):
            kept_vecs = np.vstack([self.index.reconstruct(i) for i in keep_indices]).astype("float32")
            dim = int(kept_vecs.shape[1])
            new_index = faiss.IndexFlatIP(dim)
            new_index.add(kept_vecs)
            self.index = new_index
            self.save()
            return
        self.build(remaining_chunks)

    def save(self) -> None:
        if self.index is None:
            return
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(self.index_path))

    def load(self) -> bool:
        if not self.index_path.exists():
            self.index = None
            return False
        self.index = faiss.read_index(str(self.index_path))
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
        if self.index is None and not self.load():
            self.build(chunks)
        if self.index is None or self.index.ntotal == 0:
            return []

        search_k = int(self.index.ntotal) if allowed_doc_ids is not None else min(top_k, self.index.ntotal, len(chunks))
        query_vec = self.encode_texts([query])
        scores, indices = self.index.search(query_vec, search_k)

        results: list[dict[str, Any]] = []
        for idx, score in zip(indices[0], scores[0]):
            if idx < 0 or idx >= len(chunks):
                continue
            chunk = chunks[int(idx)]
            if allowed_doc_ids is not None and chunk["document_id"] not in allowed_doc_ids:
                continue
            rank = len(results) + 1
            results.append(
                {
                    "rank": rank,
                    "chunk_index": int(idx),
                    "chunk_id": chunk["chunk_id"],
                    "document_id": chunk["document_id"],
                    "source_file": chunk["source_file"],
                    "page_number": int(chunk["page_number"]),
                    "score": float(score),
                    "text": chunk["text"],
                }
            )
            if len(results) >= top_k:
                break
        return results
