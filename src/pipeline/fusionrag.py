from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from typing import Any

from src.config.settings import Settings
from src.db.database import Database
from src.generation.llm import LLMClient, LLMConfigError
from src.generation.prompt_builder import AnswerFormat, build_prompt
from src.ingestion.chunker import chunk_document_pages
from src.ingestion.cleaner import clean_document_pages
from src.ingestion.extractor import extract_pdf_pages
from src.reranking.cross_encoder import CrossEncoderReranker
from src.retrieval.bm25 import BM25Retriever
from src.retrieval.dense import DenseRetriever
from src.retrieval.rrf import reciprocal_rank_fusion


_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "what", "which", "where",
    "when", "how", "who", "give", "tell", "show", "make", "find", "does", "are",
    "was", "were", "have", "has", "had", "can", "could", "will", "would", "about",
    "into", "your", "our", "you", "pdf", "pdfs", "doc", "docs", "document",
    "documents", "file", "files", "page", "pages", "summary", "summarize",
    "overview", "explain", "describe", "compare", "comparison", "list", "all",
    "please", "me", "my", "of", "in", "on", "to", "is", "it", "a", "an",
}

_SUMMARY_HINTS = (
    "summary", "summarize", "overview", "what is in", "what's in", "contents",
    "tell me about", "explain this", "explain my", "key points",
)


def _query_targets_documents(
    question: str,
    chunks: list[dict[str, Any]],
    uploaded_doc_ids: set[str],
) -> tuple[list[str], bool]:
    """Return (matched_document_ids, is_summary_query) based on filename or uploaded intent."""
    q_lower = question.lower()
    is_summary = any(hint in q_lower for hint in _SUMMARY_HINTS)
    q_tokens = {
        tok for tok in re.findall(r"[a-z0-9]+", q_lower)
        if len(tok) >= 3 and tok not in _STOPWORDS
    }

    # Explicit request targeting uploaded files (e.g. "summarize my uploaded doc")
    if ("uploaded" in q_lower or "upload" in q_lower) and uploaded_doc_ids and is_summary:
        return sorted(uploaded_doc_ids), True

    if not q_tokens:
        return [], is_summary

    doc_scores: dict[str, int] = {}
    for c in chunks:
        doc_id = c["document_id"]
        if doc_id in doc_scores:
            continue
        stem_tokens = {
            tok for tok in re.findall(r"[a-z0-9]+", Path(c["source_file"]).stem.lower())
            if len(tok) >= 3 and tok not in _STOPWORDS
        }
        overlap = len(q_tokens & stem_tokens)
        if overlap > 0:
            doc_scores[doc_id] = overlap

    if not doc_scores:
        return [], is_summary

    best_score = max(doc_scores.values())
    matched = [doc_id for doc_id, score in doc_scores.items() if score == best_score]
    return matched, is_summary


def make_document_id(filename: str, owner_email: str = "") -> str:
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(filename).stem).strip("_")
    key = f"{owner_email.lower().strip()}::{filename}" if owner_email.strip() else filename
    short_hash = hashlib.sha1(key.encode("utf-8")).hexdigest()[:6]
    return f"{stem}_{short_hash}"


def assess_confidence(reranked_chunks: list[dict[str, Any]], answer: str) -> str:
    """Estimate grounding confidence from top Cross-Encoder score and abstention check."""
    if not reranked_chunks:
        return "insufficient"
    if "insufficient evidence in the provided documents" in answer.lower():
        return "insufficient"
    top_score = float(reranked_chunks[0].get("adjusted_score", -10.0))
    if top_score >= 2.0:
        return "high"
    if top_score >= -1.0:
        return "medium"
    return "low"


class FusionRAGPipeline:
    """End-to-end FusionRAG engine: Ingestion -> BM25 + FAISS -> RRF -> Cross-Encoder -> LLM."""

    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.cfg.ensure_directories()
        self.db = Database(self.cfg.db_path)
        self.bm25 = BM25Retriever(self.cfg.bm25_index_path)
        self.dense = DenseRetriever(self.cfg.faiss_index_path, self.cfg.embedding_model_name)
        self.reranker = CrossEncoderReranker(
            model_name=self.cfg.cross_encoder_name,
            reference_penalty=self.cfg.reference_penalty,
            max_chars_per_chunk=self.cfg.max_chars_per_chunk,
        )
        self.llm = LLMClient(self.cfg)
        self._chunks_cache: list[dict[str, Any]] | None = None

    def get_chunks(self, refresh: bool = False) -> list[dict[str, Any]]:
        if self._chunks_cache is None or refresh:
            self._chunks_cache = self.db.get_all_chunks_ordered()
        return self._chunks_cache

    def ingest_pdf(self, pdf_path: Path, is_uploaded: bool = True, owner_email: str = "") -> dict[str, Any]:
        """Extract, clean, chunk, persist to SQLite, and incrementally update BM25 + FAISS."""
        path = Path(pdf_path)
        extracted = extract_pdf_pages(path)
        cleaned_pages = clean_document_pages(extracted["pages"])
        if not cleaned_pages:
            raise ValueError("No usable text remained after cleaning document pages.")

        clean_owner = owner_email.lower().strip()
        doc_id = make_document_id(path.name, owner_email=clean_owner)
        existing_doc = self.db.get_document(doc_id)

        chunks = chunk_document_pages(
            document_id=doc_id,
            source_file=path.name,
            pages=cleaned_pages,
            chunk_size_words=self.cfg.chunk_size_words,
            chunk_overlap_words=self.cfg.chunk_overlap_words,
            min_chunk_words=self.cfg.min_chunk_words,
        )
        if not chunks:
            raise ValueError("Document produced 0 chunks meeting the minimum word threshold.")

        self.db.upsert_document(
            document_id=doc_id,
            title=extracted["title"],
            source_file=path.name,
            file_path=str(path),
            file_size_bytes=path.stat().st_size,
            page_count=extracted["page_count"],
            chunk_count=len(chunks),
            status="indexed",
            is_uploaded=is_uploaded,
            owner_email=clean_owner,
        )
        self.db.replace_document_chunks(doc_id, chunks)

        all_chunks = self.get_chunks(refresh=True)
        # If updating an existing doc or index doesn't match count, do a clean rebuild; else incremental FAISS append
        if existing_doc is not None or not self.dense.load() or (
            self.dense.index is not None and self.dense.index.ntotal + len(chunks) != len(all_chunks)
        ):
            self.dense.build(all_chunks)
        else:
            self.dense.add_chunks(chunks)

        self.bm25.build(all_chunks)

        return {
            "document_id": doc_id,
            "title": extracted["title"],
            "source_file": path.name,
            "page_count": extracted["page_count"],
            "chunk_count": len(chunks),
            "status": "indexed",
        }

    def rebuild_indexes(self) -> dict[str, Any]:
        """Rebuild both BM25 and FAISS indexes from all chunks stored in SQLite."""
        all_chunks = self.get_chunks(refresh=True)
        self.bm25.build(all_chunks)
        self.dense.build(all_chunks)
        return {
            "chunks_indexed": len(all_chunks),
            "bm25_ready": self.bm25.bm25 is not None,
            "faiss_vectors": int(self.dense.index.ntotal) if self.dense.index is not None else 0,
        }

    def delete_document(self, document_id: str, user_email: str | None = None) -> bool:
        doc = self.db.get_document(document_id)
        if not doc:
            return False
        if user_email is not None:
            owner = (doc.get("owner_email") or "").lower().strip()
            if owner and owner != user_email.lower().strip():
                return False
        old_chunks = self.get_chunks()
        keep_indices = [idx for idx, c in enumerate(old_chunks) if c["document_id"] != document_id]
        file_path = Path(doc["file_path"])
        deleted = self.db.delete_document(document_id)
        if deleted:
            if doc.get("is_uploaded") and file_path.exists():
                file_path.unlink(missing_ok=True)
            remaining = self.get_chunks(refresh=True)
            self.bm25.build(remaining)
            self.dense.remove_indices_and_save(
                keep_indices=keep_indices,
                remaining_chunks=remaining,
                expected_old_total=len(old_chunks),
            )
        return deleted

    def sync_raw_directory(self) -> list[dict[str, Any]]:
        """Ingest any shared PDFs placed in data/raw/ (outside per-user uploads/) not yet in SQLite."""
        existing_files = {Path(d["file_path"]).resolve() for d in self.db.list_documents()}
        uploads_root = self.cfg.uploads_dir.resolve()
        ingested: list[dict[str, Any]] = []
        for pdf_path in sorted(self.cfg.raw_dir.rglob("*.pdf")):
            resolved = pdf_path.resolve()
            if uploads_root == resolved or uploads_root in resolved.parents:
                continue
            if resolved not in existing_files:
                ingested.append(self.ingest_pdf(pdf_path, is_uploaded=False, owner_email=""))
        return ingested

    def query(
        self,
        question: str,
        answer_format: AnswerFormat = "direct",
        user_email: str = "demo@fusionrag.ai",
        provider_override: str | None = None,
    ) -> dict[str, Any]:
        """Execute full FusionRAG pipeline and persist query telemetry to SQLite."""
        total_start = time.perf_counter()
        chunks = self.get_chunks()
        visible_docs = self.db.list_documents(user_email=user_email)
        allowed_doc_ids = {d["document_id"] for d in visible_docs}
        user_chunks = [c for c in chunks if c["document_id"] in allowed_doc_ids]
        if not user_chunks:
            raise ValueError("Knowledge base is empty. Upload at least one PDF first.")

        # 1. BM25 retrieval (scoped to shared defaults + user's uploads)
        t0 = time.perf_counter()
        bm25_results = self.bm25.retrieve(
            question,
            chunks,
            top_k=self.cfg.bm25_top_k,
            allowed_doc_ids=allowed_doc_ids,
        )
        bm25_ms = (time.perf_counter() - t0) * 1000.0

        # 2. Dense retrieval (scoped to shared defaults + user's uploads)
        t1 = time.perf_counter()
        dense_results = self.dense.retrieve(
            question,
            chunks,
            top_k=self.cfg.dense_top_k,
            allowed_doc_ids=allowed_doc_ids,
        )
        dense_ms = (time.perf_counter() - t1) * 1000.0

        # 3. RRF Fusion
        t2 = time.perf_counter()
        rrf_results = reciprocal_rank_fusion(
            bm25_results,
            dense_results,
            k=self.cfg.rrf_k,
            top_k=self.cfg.rrf_top_k,
        )
        rrf_ms = (time.perf_counter() - t2) * 1000.0

        # 3b. Filename / uploaded-document awareness scoped to this user's visible documents
        uploaded_ids = {d["document_id"] for d in visible_docs if d.get("is_uploaded")}
        matched_doc_ids, is_summary = _query_targets_documents(question, user_chunks, uploaded_ids)
        targeted_summary = bool(matched_doc_ids) and is_summary and len(matched_doc_ids) <= 2

        if matched_doc_ids:
            matched_set = set(matched_doc_ids)
            seen_ids = {c["chunk_id"] for c in rrf_results}
            extra_chunks: list[dict[str, Any]] = []
            for c in user_chunks:
                if c["document_id"] in matched_set and c["chunk_id"] not in seen_ids:
                    extra_chunks.append(
                        {
                            "chunk_id": c["chunk_id"],
                            "document_id": c["document_id"],
                            "source_file": c["source_file"],
                            "page_number": int(c["page_number"]),
                            "text": c["text"],
                            "rrf_score": 0.0,
                            "bm25_rank": None,
                            "dense_rank": None,
                        }
                    )
                    seen_ids.add(c["chunk_id"])
            if targeted_summary:
                # For explicit summaries of 1-2 named/uploaded PDFs, present their pages in order first
                matched_only = [
                    c for c in (extra_chunks + rrf_results) if c["document_id"] in matched_set
                ]
                # Deduplicate preserving page order for clean document-wide summary
                dedup: dict[str, dict[str, Any]] = {}
                for c in matched_only:
                    dedup[c["chunk_id"]] = c
                ordered_matched = sorted(
                    dedup.values(),
                    key=lambda x: (x["source_file"], int(x["page_number"])),
                )
                rrf_results = ordered_matched
            else:
                rrf_results = rrf_results + extra_chunks[:10]

        # 4. Cross-Encoder reranking + reference penalty
        t3 = time.perf_counter()
        if targeted_summary and len(rrf_results) <= self.cfg.final_context_k:
            reranked = self.reranker.rerank(
                question,
                rrf_results,
                final_k=self.cfg.final_context_k,
            )
            # Keep natural page order for whole-document summaries
            reranked.sort(key=lambda x: (x["source_file"], int(x["page_number"])))
            for idx, item in enumerate(reranked, start=1):
                item["final_rank"] = idx
        else:
            pool = self.reranker.rerank(
                question,
                rrf_results,
                final_k=len(rrf_results),
            )
            matched_set = set(matched_doc_ids)
            for item in pool:
                bonus = 0.0
                if item["document_id"] in matched_set:
                    bonus += 4.0
                if (
                    item.get("bm25_rank")
                    and item["bm25_rank"] <= 2
                    and item.get("dense_rank")
                    and item["dense_rank"] <= 2
                ):
                    bonus += 2.0
                item["_blended_score"] = item["adjusted_score"] + bonus
            pool.sort(key=lambda x: x["_blended_score"], reverse=True)
            reranked = pool[: self.cfg.final_context_k]
            for idx, item in enumerate(reranked, start=1):
                item["final_rank"] = idx
        rerank_ms = (time.perf_counter() - t3) * 1000.0

        # 5. Prompt construction + LLM generation
        system_instruction, user_prompt = build_prompt(
            question=question,
            contexts=reranked,
            answer_format=answer_format,
            max_chars_per_chunk=self.cfg.max_llm_chars_per_chunk,
        )

        llm_error: str | None = None
        llm_provider = (provider_override or self.cfg.llm_provider).lower()
        llm_model = self.cfg.gemini_model if llm_provider == "gemini" else self.cfg.groq_model
        try:
            llm_res = self.llm.generate(
                system_instruction=system_instruction,
                user_prompt=user_prompt,
                provider_override=provider_override,
            )
            answer = llm_res["text"]
            llm_ms = float(llm_res["latency_ms"])
            llm_provider = llm_res["provider"]
            llm_model = llm_res["model"]
        except LLMConfigError as exc:
            llm_error = str(exc)
            llm_ms = 0.0
            answer = (
                f"Retrieval succeeded across {len(reranked)} ranked chunks, "
                f"but LLM generation is not configured yet: {llm_error}"
            )

        total_ms = (time.perf_counter() - total_start) * 1000.0
        confidence = "insufficient" if llm_error else assess_confidence(reranked, answer)

        citations = [
            {
                "rank": item["final_rank"],
                "chunk_id": item["chunk_id"],
                "document_id": item["document_id"],
                "source_file": item["source_file"],
                "page_number": item["page_number"],
                "cross_encoder_score": round(item["cross_encoder_score"], 4),
                "reference_penalty": round(item["reference_penalty"], 2),
                "adjusted_score": round(item["adjusted_score"], 4),
                "rrf_score": round(item["rrf_score"], 6),
                "bm25_rank": item.get("bm25_rank"),
                "dense_rank": item.get("dense_rank"),
                "text": item["text"],
            }
            for item in reranked
        ]

        timing_ms = {
            "bm25_ms": round(bm25_ms, 2),
            "dense_ms": round(dense_ms, 2),
            "rrf_ms": round(rrf_ms, 2),
            "rerank_ms": round(rerank_ms, 2),
            "llm_ms": round(llm_ms, 2),
            "total_ms": round(total_ms, 2),
        }

        log_id = self.db.insert_query_log(
            user_email=user_email,
            question=question,
            answer_format=answer_format,
            answer=answer,
            confidence=confidence,
            citations=citations,
            retrieved=citations,
            timing_ms=timing_ms,
        )

        return {
            "log_id": log_id,
            "question": question,
            "answer_format": answer_format,
            "answer": answer,
            "confidence": confidence,
            "llm_provider": llm_provider,
            "llm_model": llm_model,
            "llm_error": llm_error,
            "rrf_candidate_count": len(rrf_results),
            "citations": citations,
            "timing_ms": timing_ms,
        }
