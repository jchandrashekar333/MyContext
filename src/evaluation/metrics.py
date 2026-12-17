from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any
import numpy as np


def normalize_source(source: str | None) -> str:
    """Normalize source filenames across .pdf / .json / _review variants (fixes Colab Cell 126 bug)."""
    if not source:
        return ""
    s = Path(str(source).strip()).name.lower()
    s = re.sub(r"\.(pdf|json)$", "", s)
    s = s.replace("_review", "")
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def extract_timing(result: dict[str, Any]) -> dict[str, float | None]:
    """Read timing cleanly from either nested `timing` dict or flat fields."""
    timing = result.get("timing")
    if isinstance(timing, dict):
        return {
            "retrieval_seconds": timing.get("retrieval_seconds"),
            "generation_seconds": timing.get("generation_seconds"),
            "total_seconds": timing.get("total_seconds"),
        }
    return {
        "retrieval_seconds": result.get("retrieval_time"),
        "generation_seconds": result.get("generation_time"),
        "total_seconds": result.get("total_time"),
    }


def evaluate_experiment_results(
    questions: list[dict[str, Any]],
    results: list[dict[str, Any]],
    k: int = 5,
) -> dict[str, Any]:
    """Compute document & page retrieval metrics (Hit Rate, Precision@K, Recall@K, MRR, NDCG@K) + latency."""
    q_map = {q["id"]: q for q in questions}

    doc_hits: list[float] = []
    doc_precisions: list[float] = []
    doc_mrrs: list[float] = []
    doc_ndcgs: list[float] = []
    page_hits: list[float] = []

    retrieval_times: list[float] = []
    generation_times: list[float] = []
    total_times: list[float] = []

    for res in results:
        qid = res.get("id")
        if qid not in q_map:
            continue

        evidence = q_map[qid].get("evidence", {})
        expected_doc = normalize_source(evidence.get("source_file") or evidence.get("source"))
        expected_page = evidence.get("page")

        contexts = res.get("retrieved_context", [])[:k]
        retrieved_docs = [
            normalize_source(c.get("source_file") or c.get("source") or c.get("document_id"))
            for c in contexts
        ]
        retrieved_pages = [c.get("page_number") or c.get("page") for c in contexts]

        # Document-level Hit Rate / Recall
        hit = 1.0 if expected_doc and expected_doc in retrieved_docs else 0.0
        doc_hits.append(hit)

        # Chunk-level Document Precision@K
        if retrieved_docs and expected_doc:
            rel_count = sum(1 for d in retrieved_docs if d == expected_doc)
            doc_precisions.append(rel_count / len(retrieved_docs))
        else:
            doc_precisions.append(0.0)

        # MRR & NDCG@K (binary relevance on document match)
        first_rank = next((idx + 1 for idx, d in enumerate(retrieved_docs) if d == expected_doc), None)
        doc_mrrs.append(1.0 / first_rank if first_rank else 0.0)

        dcg = sum(
            (1.0 / math.log2(idx + 2))
            for idx, d in enumerate(retrieved_docs)
            if expected_doc and d == expected_doc
        )
        ideal_rel = sum(1 for d in retrieved_docs if expected_doc and d == expected_doc)
        idcg = sum(1.0 / math.log2(idx + 2) for idx in range(max(1, ideal_rel))) if ideal_rel > 0 else 1.0
        doc_ndcgs.append(dcg / idcg if ideal_rel > 0 else 0.0)

        # Page-level hit (exact source + page match)
        page_hit = 0.0
        if expected_doc and expected_page is not None:
            for d, p in zip(retrieved_docs, retrieved_pages):
                if d == expected_doc and str(p) == str(expected_page):
                    page_hit = 1.0
                    break
        page_hits.append(page_hit)

        timing = extract_timing(res)
        if timing["retrieval_seconds"] is not None:
            retrieval_times.append(float(timing["retrieval_seconds"]))
        if timing["generation_seconds"] is not None:
            generation_times.append(float(timing["generation_seconds"]))
        if timing["total_seconds"] is not None:
            total_times.append(float(timing["total_seconds"]))

    return {
        "evaluated_questions": len(doc_hits),
        "document_hit_rate": round(float(np.mean(doc_hits) * 100), 2) if doc_hits else 0.0,
        "document_precision_at_k": round(float(np.mean(doc_precisions) * 100), 2) if doc_precisions else 0.0,
        "page_hit_rate": round(float(np.mean(page_hits) * 100), 2) if page_hits else 0.0,
        "mrr": round(float(np.mean(doc_mrrs)), 4) if doc_mrrs else 0.0,
        "ndcg_at_k": round(float(np.mean(doc_ndcgs)), 4) if doc_ndcgs else 0.0,
        "avg_retrieval_seconds": round(float(np.mean(retrieval_times)), 3) if retrieval_times else None,
        "avg_generation_seconds": round(float(np.mean(generation_times)), 3) if generation_times else None,
        "avg_total_seconds": round(float(np.mean(total_times)), 3) if total_times else None,
    }


def load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))
