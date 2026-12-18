from __future__ import annotations

import os
import re
import sys
from typing import Any
from sentence_transformers import CrossEncoder

REFERENCE_TERMS = ("references", "bibliography", "works cited", "reference list")


def reference_score(text: str) -> float:
    """Heuristic score identifying bibliography/reference-heavy chunks to suppress noise."""
    text_lower = text.lower()
    score = 0.0
    if any(term in text_lower for term in REFERENCE_TERMS):
        score += 1.0
    if "doi.org" in text_lower:
        score += 0.5
    if "http://" in text_lower or "https://" in text_lower:
        score += 0.5
    if len(re.findall(r"\[\d+\]", text)) >= 5:
        score += 0.5
    return score


class CrossEncoderReranker:
    """Pairwise Cross-Encoder reranker with reference-section penalty."""

    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        reference_penalty: float = 0.5,
        max_chars_per_chunk: int = 2200,
    ):
        self.model_name = model_name
        self.reference_penalty = reference_penalty
        self.max_chars_per_chunk = max_chars_per_chunk
        self._model: CrossEncoder | None = None

    @property
    def model(self) -> CrossEncoder:
        if self._model is None:
            # On HF ZeroGPU, FastAPI runs outside @spaces.GPU so PyTorch must stay on CPU
            device = "cpu" if ("spaces" in sys.modules or os.environ.get("SPACE_ID")) else None
            self._model = CrossEncoder(self.model_name, device=device)
        return self._model

    def _text_windows(self, text: str) -> list[str]:
        """Split long chunks into overlapping windows so Cross-Encoder inspects the entire page."""
        limit = self.max_chars_per_chunk
        if len(text) <= limit:
            return [text]
        stride = max(400, int(limit * 0.65))
        windows: list[str] = []
        start = 0
        while start < len(text):
            windows.append(text[start : start + limit])
            if start + limit >= len(text):
                break
            start += stride
        return windows

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        final_k: int = 5,
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []

        pairs: list[tuple[str, str]] = []
        pair_owner: list[int] = []
        for idx, c in enumerate(candidates):
            source_file = c.get("source_file")
            prefix = f"Document: {source_file}\n" if source_file else ""
            for window in self._text_windows(c["text"]):
                pairs.append((query, f"{prefix}{window}" if prefix else window))
                pair_owner.append(idx)

        raw_scores = self.model.predict(pairs, show_progress_bar=False)
        max_scores = [-1e9] * len(candidates)
        for owner_idx, score in zip(pair_owner, raw_scores):
            val = float(score)
            if val > max_scores[owner_idx]:
                max_scores[owner_idx] = val

        reranked: list[dict[str, Any]] = []
        for item, score in zip(candidates, max_scores):
            penalty = self.reference_penalty if reference_score(item["text"]) > 0 else 0.0
            adjusted = float(score) - penalty
            enriched = dict(item)
            enriched["cross_encoder_score"] = float(score)
            enriched["reference_penalty"] = float(penalty)
            enriched["adjusted_score"] = float(adjusted)
            reranked.append(enriched)

        reranked.sort(key=lambda x: x["adjusted_score"], reverse=True)
        top_items = reranked[:final_k]
        for rank, item in enumerate(top_items, start=1):
            item["final_rank"] = rank
        return top_items
