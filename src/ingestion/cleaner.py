from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any

LIGATURE_REPLACEMENTS = {
    "ﬁ": "fi",
    "ﬂ": "fl",
    "ﬀ": "ff",
    "ﬃ": "ffi",
    "ﬄ": "ffl",
    "–": "-",
    "—": "-",
    "−": "-",
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
}

FRONT_MATTER_PATTERNS = (
    "table of contents",
    "list of figures",
    "list of tables",
    "all rights reserved",
)


def clean_text(text: str) -> str:
    """Clean extracted PDF text while preserving technical meaning."""
    text = text.replace("\xa0", " ").replace("\xad", "").replace("\u200b", "")
    text = unicodedata.normalize("NFKC", text)

    for old, new in LIGATURE_REPLACEMENTS.items():
        text = text.replace(old, new)

    text = re.sub(r"\[([^\]]+)\]\(mailto:[^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    text = re.sub(r"(?m)^\s*\d+\s*$", "", text)
    return text.strip()


def looks_like_front_matter(text: str) -> bool:
    """Conservatively identify non-technical front-matter pages."""
    first_part = text[:1000].lower()
    if any(pattern in first_part for pattern in FRONT_MATTER_PATTERNS):
        return True
    # Only drop pure TOC/copyright pages with short body or dot-leaders
    if first_part.count("....") >= 4:
        return True
    return False


def strip_repeated_headers_footers(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove lines repeated across >=40% of pages (headers/footers) when doc has >=4 pages."""
    if len(pages) < 4:
        return pages

    line_doc_freq: Counter[str] = Counter()
    for page in pages:
        unique_lines = {
            line.strip()
            for line in page["text"].splitlines()
            if 4 <= len(line.strip()) <= 140
        }
        for line in unique_lines:
            line_doc_freq[line] += 1

    threshold = max(3, int(len(pages) * 0.4))
    repeated = {line for line, count in line_doc_freq.items() if count >= threshold}
    if not repeated:
        return pages

    cleaned_pages: list[dict[str, Any]] = []
    for page in pages:
        kept_lines = [line for line in page["text"].splitlines() if line.strip() not in repeated]
        text = "\n".join(kept_lines).strip()
        if text:
            cleaned_pages.append({"page": page["page"], "text": text})
    return cleaned_pages


def clean_document_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run full page-level cleaning and repeated header/footer removal."""
    cleaned: list[dict[str, Any]] = []
    for page in pages:
        text = clean_text(page.get("text", ""))
        if not text:
            continue
        if len(pages) > 5 and looks_like_front_matter(text):
            continue
        cleaned.append({"page": int(page["page"]), "text": text})
    return strip_repeated_headers_footers(cleaned)
