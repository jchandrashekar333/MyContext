from __future__ import annotations

from typing import Any


def reciprocal_rank_fusion(
    bm25_results: list[dict[str, Any]],
    dense_results: list[dict[str, Any]],
    k: int = 60,
    top_k: int = 20,
) -> list[dict[str, Any]]:
    """Fuse sparse BM25 and dense FAISS rankings using Reciprocal Rank Fusion."""
    fused: dict[str, dict[str, Any]] = {}

    for source_name, results in (("bm25_rank", bm25_results), ("dense_rank", dense_results)):
        for item in results:
            cid = item["chunk_id"]
            if cid not in fused:
                fused[cid] = {
                    "chunk_id": cid,
                    "chunk_index": item["chunk_index"],
                    "document_id": item["document_id"],
                    "source_file": item["source_file"],
                    "page_number": int(item["page_number"]),
                    "text": item["text"],
                    "rrf_score": 0.0,
                    "bm25_rank": None,
                    "dense_rank": None,
                }
            fused[cid]["rrf_score"] += 1.0 / (k + int(item["rank"]))
            fused[cid][source_name] = int(item["rank"])

    ranked = sorted(fused.values(), key=lambda x: x["rrf_score"], reverse=True)[:top_k]
    for rank, item in enumerate(ranked, start=1):
        item["rrf_rank"] = rank
    return ranked
