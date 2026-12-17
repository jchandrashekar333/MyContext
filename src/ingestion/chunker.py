from __future__ import annotations

import re
from typing import Any


def chunk_document_pages(
    document_id: str,
    source_file: str,
    pages: list[dict[str, Any]],
    chunk_size_words: int = 1200,
    chunk_overlap_words: int = 20,
    min_chunk_words: int = 30,
) -> list[dict[str, Any]]:
    """Split cleaned pages into page-scoped overlapping word chunks (1200w / 20w default)."""
    if chunk_overlap_words >= chunk_size_words:
        raise ValueError("chunk_overlap_words must be smaller than chunk_size_words")

    step = chunk_size_words - chunk_overlap_words
    chunks: list[dict[str, Any]] = []
    seq = 1

    for page_data in pages:
        page_number = int(page_data["page"])
        text = re.sub(r"\s+", " ", page_data.get("text", "")).strip()
        if not text:
            continue

        words = text.split()
        if len(words) < min_chunk_words and len(pages) > 1:
            continue

        start = 0
        while start < len(words):
            chunk_words = words[start : start + chunk_size_words]
            if len(chunk_words) < min_chunk_words and start > 0:
                break

            chunk_text = " ".join(chunk_words).strip()
            chunks.append(
                {
                    "chunk_id": f"{document_id}_p{page_number}_c{seq:04d}",
                    "document_id": document_id,
                    "source_file": source_file,
                    "page_number": page_number,
                    "section": "",
                    "text": chunk_text,
                    "word_count": len(chunk_words),
                }
            )
            seq += 1

            if start + chunk_size_words >= len(words):
                break
            start += step

    return chunks
