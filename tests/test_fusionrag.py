from __future__ import annotations

import pymupdf
from fastapi.testclient import TestClient

from api.main import create_app
from src.config.settings import Settings
from src.evaluation.metrics import evaluate_experiment_results, normalize_source
from src.ingestion.chunker import chunk_document_pages
from src.ingestion.cleaner import clean_document_pages
from src.reranking.cross_encoder import reference_score
from src.retrieval.bm25 import BM25Retriever
from src.retrieval.rrf import reciprocal_rank_fusion


def _make_sample_pdf(path, pages_text: list[str]) -> None:
    doc = pymupdf.open()
    for txt in pages_text:
        page = doc.new_page()
        page.insert_text((72, 72), txt)
    doc.save(str(path))
    doc.close()


def test_cleaner_and_chunker_preserve_pages() -> None:
    raw_pages = [
        {"page": 1, "text": "Table of Contents\n1. Introduction .... 1\n2. Methods .... 5"},
        {"page": 2, "text": "Design for Addi-\ntive Manufacturing improves surface rough-\nness and part consolidation. " * 10},
    ]
    # len(pages) == 2 so front-matter rule keeps short test docs; verify hyphenation unwrap
    cleaned = clean_document_pages(raw_pages)
    assert any("Additive Manufacturing" in p["text"] for p in cleaned)
    chunks = chunk_document_pages("doc1", "doc1.pdf", cleaned, chunk_size_words=40, chunk_overlap_words=5, min_chunk_words=10)
    assert len(chunks) >= 1
    assert all(c["source_file"] == "doc1.pdf" for c in chunks)


def test_bm25_and_rrf_ranking(tmp_path) -> None:
    chunks = [
        {"chunk_id": "c1", "document_id": "d1", "source_file": "a.pdf", "page_number": 1, "text": "surface roughness in laser powder bed fusion"},
        {"chunk_id": "c2", "document_id": "d1", "source_file": "a.pdf", "page_number": 2, "text": "lattice structures reduce weight in aerospace parts"},
        {"chunk_id": "c3", "document_id": "d2", "source_file": "b.pdf", "page_number": 4, "text": "residual stress causes warping during metal AM"},
    ]
    bm25 = BM25Retriever(tmp_path / "bm25.pkl")
    bm25.build(chunks)
    bm25_res = bm25.retrieve("surface roughness", chunks, top_k=3)
    assert bm25_res[0]["chunk_id"] == "c1"

    dense_res = [
        {"rank": 1, "chunk_index": 2, "chunk_id": "c3", "document_id": "d2", "source_file": "b.pdf", "page_number": 4, "score": 0.9, "text": chunks[2]["text"]},
        {"rank": 2, "chunk_index": 0, "chunk_id": "c1", "document_id": "d1", "source_file": "a.pdf", "page_number": 1, "score": 0.8, "text": chunks[0]["text"]},
    ]
    fused = reciprocal_rank_fusion(bm25_res, dense_res, k=60, top_k=3)
    assert fused[0]["chunk_id"] == "c1"
    assert fused[0]["bm25_rank"] == 1
    assert fused[0]["dense_rank"] == 2


def test_reference_penalty_detects_bibliography() -> None:
    bib = "References\n[1] Smith 2020 doi.org/10.1000/xyz\n[2] Lee [3] Kim [4] Rao [5] Chen"
    body = "Laser power and scan speed strongly influence surface roughness in metal PBF."
    assert reference_score(bib) > 0.0
    assert reference_score(body) == 0.0


def test_reranker_scores_windows_past_2200_chars() -> None:
    from src.reranking.cross_encoder import CrossEncoderReranker

    reranker = CrossEncoderReranker(max_chars_per_chunk=500)

    class _KeywordScorer:
        def predict(self, pairs, show_progress_bar=False):
            return [5.0 if "target_phrase" in chunk else 0.1 for _, chunk in pairs]

    reranker._model = _KeywordScorer()
    long_chunk = ("filler " * 150) + "target_phrase explaining DfAM vs DfM"
    res = reranker.rerank("DfAM vs DfM", [{"chunk_id": "c1", "text": long_chunk}], final_k=1)
    assert res[0]["cross_encoder_score"] == 5.0


def test_normalize_source_fixes_json_vs_pdf_bug() -> None:
    assert normalize_source("04_DfAM_Unified_Framework_2026.json") == normalize_source("04_DfAM_Unified_Framework_2026.pdf")
    assert normalize_source("02_DfAM_Review_Methods_and_Software.pdf") == normalize_source("02_DfAM_Methods_and_Software.json")

    questions = [{"id": "Q001", "evidence": {"source_file": "04_DfAM_Unified_Framework_2026.json", "page": 6}}]
    results = [{
        "id": "Q001",
        "retrieved_context": [{"source_file": "04_DfAM_Unified_Framework_2026.pdf", "page_number": 6}],
        "timing": {"retrieval_seconds": 0.15, "generation_seconds": 1.2, "total_seconds": 1.35},
    }]
    metrics = evaluate_experiment_results(questions, results, k=5)
    assert metrics["document_hit_rate"] == 100.0
    assert metrics["page_hit_rate"] == 100.0
    assert metrics["mrr"] == 1.0
    assert metrics["avg_retrieval_seconds"] == 0.15


def test_api_auth_upload_and_query_flow(tmp_path) -> None:
    import numpy as np

    cfg = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        raw_dir=tmp_path / "data" / "raw",
        uploads_dir=tmp_path / "data" / "raw" / "uploads",
        processed_dir=tmp_path / "data" / "processed",
        evaluation_dir=tmp_path / "data" / "evaluation",
        db_path=tmp_path / "data" / "fusionrag.db",
        bm25_index_path=tmp_path / "indexes" / "bm25" / "bm25.pkl",
        faiss_index_path=tmp_path / "indexes" / "dense" / "faiss_index.bin",
        gemini_api_key="",
        groq_api_key="",
    )
    app = create_app(cfg)
    # Use deterministic offline encoder/reranker stubs so unit tests run without network access
    pipeline = app.state.pipeline
    pipeline.dense.encode_texts = lambda texts: np.ones((len(texts), 8), dtype="float32") / np.sqrt(8.0)

    class _StubReranker:
        def predict(self, pairs, show_progress_bar=False):
            return [3.5 for _ in pairs]

    pipeline.reranker._model = _StubReranker()
    client = TestClient(app)

    # Demo login
    auth_res = client.post("/api/auth/demo")
    assert auth_res.status_code == 200
    token = auth_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Upload a synthetic PDF
    pdf_path = tmp_path / "sample_dfam.pdf"
    _make_sample_pdf(
        pdf_path,
        [
            "Surface roughness in laser powder bed fusion is governed by layer thickness, hatch spacing, "
            "laser power, scan speed, and build orientation angle across overhang geometries. " * 4
        ],
    )
    with open(pdf_path, "rb") as f:
        up_res = client.post("/api/documents", files={"file": ("sample_dfam.pdf", f, "application/pdf")}, headers=headers)
    assert up_res.status_code == 200
    doc_id = up_res.json()["document"]["document_id"]

    # Query (runs full BM25 + FAISS + RRF + CrossEncoder retrieval; gracefully handles missing API key)
    q_res = client.post("/api/query", json={"question": "What governs surface roughness?", "answer_format": "direct"}, headers=headers)
    assert q_res.status_code == 200
    payload = q_res.json()
    assert len(payload["citations"]) == 1
    assert payload["citations"][0]["source_file"] == "sample_dfam.pdf"
    assert payload["timing_ms"]["rerank_ms"] >= 0

    # Delete document
    del_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True


def test_filename_aware_retrieval_matches_uploaded_resume(tmp_path) -> None:
    import numpy as np
    from src.pipeline.fusionrag import FusionRAGPipeline

    cfg = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        raw_dir=tmp_path / "data" / "raw",
        uploads_dir=tmp_path / "data" / "raw" / "uploads",
        processed_dir=tmp_path / "data" / "processed",
        evaluation_dir=tmp_path / "data" / "evaluation",
        db_path=tmp_path / "data" / "fusionrag.db",
        bm25_index_path=tmp_path / "indexes" / "bm25" / "bm25.pkl",
        faiss_index_path=tmp_path / "indexes" / "dense" / "faiss_index.bin",
        gemini_api_key="",
        groq_api_key="",
    )
    pipeline = FusionRAGPipeline(cfg)
    pipeline.dense.encode_texts = lambda texts: np.ones((len(texts), 8), dtype="float32") / np.sqrt(8.0)

    class _BiasWrongDocReranker:
        def predict(self, pairs, show_progress_bar=False):
            return [2.0 if "manufacturing" in chunk.lower() else -5.0 for _, chunk in pairs]

    pipeline.reranker._model = _BiasWrongDocReranker()

    am_pdf = tmp_path / "other_am_paper.pdf"
    resume_pdf = tmp_path / "resume_freelance_1_.pdf"
    _make_sample_pdf(
        am_pdf,
        ["Summary of additive manufacturing laser powder bed fusion tolerances and energy efficiency. " * 6],
    )
    _make_sample_pdf(
        resume_pdf,
        ["Chandra Sekhara Quality Assurance Engineer skilled in Java, JMeter, Jenkins, Jira, and Playwright. " * 5],
    )
    pipeline.ingest_pdf(am_pdf, is_uploaded=False)
    pipeline.ingest_pdf(resume_pdf, is_uploaded=True)

    res = pipeline.query("give the resume summary")
    assert res["citations"]
    assert res["citations"][0]["source_file"] == "resume_freelance_1_.pdf"


def test_per_user_document_and_log_isolation(tmp_path) -> None:
    import numpy as np

    cfg = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        raw_dir=tmp_path / "data" / "raw",
        uploads_dir=tmp_path / "data" / "raw" / "uploads",
        processed_dir=tmp_path / "data" / "processed",
        evaluation_dir=tmp_path / "data" / "evaluation",
        db_path=tmp_path / "data" / "fusionrag.db",
        bm25_index_path=tmp_path / "indexes" / "bm25" / "bm25.pkl",
        faiss_index_path=tmp_path / "indexes" / "dense" / "faiss_index.bin",
        gemini_api_key="",
        groq_api_key="",
    )
    app = create_app(cfg)
    pipeline = app.state.pipeline
    pipeline.dense.encode_texts = lambda texts: np.ones((len(texts), 8), dtype="float32") / np.sqrt(8.0)

    class _StubReranker:
        def predict(self, pairs, show_progress_bar=False):
            return [3.0 for _ in pairs]

    pipeline.reranker._model = _StubReranker()

    shared_pdf = tmp_path / "default_am.pdf"
    _make_sample_pdf(shared_pdf, ["Additive manufacturing baseline process guide for all users. " * 6])
    pipeline.ingest_pdf(shared_pdf, is_uploaded=False, owner_email="")

    client = TestClient(app)
    r_a = client.post("/api/auth/register", json={"email": "alice@example.com", "name": "Alice", "password": "password123"})
    r_b = client.post("/api/auth/register", json={"email": "bob@example.com", "name": "Bob", "password": "password123"})
    headers_a = {"Authorization": f"Bearer {r_a.json()['access_token']}"}
    headers_b = {"Authorization": f"Bearer {r_b.json()['access_token']}"}

    priv_a = tmp_path / "alice_secret.pdf"
    _make_sample_pdf(priv_a, ["Alice private architecture notes and confidential checklist items. " * 6])
    with open(priv_a, "rb") as f:
        up = client.post("/api/documents", files={"file": ("alice_secret.pdf", f, "application/pdf")}, headers=headers_a)
    assert up.status_code == 200
    alice_doc_id = up.json()["document"]["document_id"]

    docs_a = [d["source_file"] for d in client.get("/api/documents", headers=headers_a).json()["documents"]]
    docs_b = [d["source_file"] for d in client.get("/api/documents", headers=headers_b).json()["documents"]]
    assert "default_am.pdf" in docs_a and "alice_secret.pdf" in docs_a
    assert "default_am.pdf" in docs_b and "alice_secret.pdf" not in docs_b

    q_b = client.post("/api/query", json={"question": "alice confidential notes", "answer_format": "direct"}, headers=headers_b)
    assert q_b.status_code == 200
    assert all(c["source_file"] != "alice_secret.pdf" for c in q_b.json()["citations"])

    q_a = client.post("/api/query", json={"question": "alice confidential notes", "answer_format": "direct"}, headers=headers_a)
    assert q_a.status_code == 200
    assert len(client.get("/api/logs", headers=headers_a).json()["logs"]) == 1
    assert len(client.get("/api/logs", headers=headers_b).json()["logs"]) == 1
    assert client.delete(f"/api/documents/{alice_doc_id}", headers=headers_b).status_code == 404

    # Deleting Alice's upload must remove vectors from FAISS without re-encoding default_am.pdf
    def _fail_if_reencoded(_texts):
        raise AssertionError("delete_document re-encoded remaining chunks unexpectedly")

    pipeline.dense.encode_texts = _fail_if_reencoded
    assert client.delete(f"/api/documents/{alice_doc_id}", headers=headers_a).status_code == 200
    assert pipeline.dense.index is not None and pipeline.dense.index.ntotal == 1
