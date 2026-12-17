from __future__ import annotations

from pathlib import Path
from typing import Any
import pymupdf


def extract_pdf_pages(pdf_path: Path) -> dict[str, Any]:
    """Extract page-level text from a PDF using PyMuPDF while preserving page numbers."""
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    doc = pymupdf.open(str(path))
    pages: list[dict[str, Any]] = []
    non_empty_chars = 0

    try:
        for page_number, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            non_empty_chars += len(text.strip())
            pages.append({"page": page_number, "text": text})
        page_count = len(doc)
        title = (doc.metadata or {}).get("title") or path.stem.replace("_", " ")
    finally:
        doc.close()

    if non_empty_chars == 0:
        raise ValueError("No extractable text found in PDF (scanned image-only PDFs require OCR).")

    return {
        "source_file": path.name,
        "title": title.strip() or path.stem,
        "page_count": page_count,
        "pages": pages,
    }
