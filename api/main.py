from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

import jwt
from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.config.settings import Settings, settings
from src.db.database import verify_password
from src.evaluation.metrics import evaluate_experiment_results, load_json
from src.generation.llm import LLMConfigError
from src.pipeline.fusionrag import FusionRAGPipeline

# Observed Colab E4-v5 100-question metrics (Cell 117) used when local eval JSONs aren't copied yet
REFERENCE_BENCHMARK = {
    "source": "Colab Notebook E4-v5 (100 Questions, Qwen2.5-1.5B-Instruct on T4 GPU)",
    "dataset_size": 100,
    "pipeline_summary": {
        "document_hit_rate": 92.00,
        "faithfulness_proxy_bge": 84.68,
        "answer_relevancy_proxy_bge": 89.35,
        "avg_retrieval_seconds": 0.15,
        "avg_generation_seconds": 5.74,
        "avg_total_seconds": 5.89,
    },
    "topic_breakdown": [
        {"topic": "Support Structures", "correct": 10, "total": 10, "hit_rate": 100.0},
        {"topic": "Build Orientation", "correct": 8, "total": 8, "hit_rate": 100.0},
        {"topic": "Residual Stress", "correct": 8, "total": 8, "hit_rate": 100.0},
        {"topic": "Process Parameters", "correct": 8, "total": 8, "hit_rate": 100.0},
        {"topic": "Post-Processing", "correct": 6, "total": 6, "hit_rate": 100.0},
        {"topic": "Energy Efficiency", "correct": 6, "total": 6, "hit_rate": 100.0},
        {"topic": "AM Technologies", "correct": 8, "total": 8, "hit_rate": 100.0},
        {"topic": "DfAM Fundamentals", "correct": 9, "total": 10, "hit_rate": 90.0},
        {"topic": "Manufacturability Constraints", "correct": 9, "total": 10, "hit_rate": 90.0},
        {"topic": "Material Selection", "correct": 7, "total": 8, "hit_rate": 87.5},
        {"topic": "Lattice Structures", "correct": 7, "total": 8, "hit_rate": 87.5},
        {"topic": "Topology Optimization", "correct": 6, "total": 10, "hit_rate": 60.0},
    ],
    "note": (
        "Copy final_100_questions.json and E1/E2/E3/E4_v5 result JSONs into data/evaluation/ "
        "to compute live corrected ablation metrics (MRR, NDCG@5, Page Hit Rate)."
    ),
}


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    name: str
    password: str = Field(min_length=6)


class QueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    answer_format: Literal["direct", "checklist", "table"] = "direct"
    provider_override: Literal["gemini", "groq"] | None = None


class FeedbackRequest(BaseModel):
    feedback: Literal[1, -1]


def create_access_token(user: dict[str, Any], cfg: Settings) -> str:
    payload = {
        "sub": user["email"],
        "name": user["name"],
        "role": user["role"],
        "exp": datetime.now(timezone.utc) + timedelta(hours=cfg.jwt_expire_hours),
    }
    return jwt.encode(payload, cfg.jwt_secret, algorithm=cfg.jwt_algorithm)


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", base)
    if not cleaned.lower().endswith(".pdf"):
        cleaned += ".pdf"
    return cleaned


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    cfg = custom_settings or settings
    pipeline = FusionRAGPipeline(cfg)

    app = FastAPI(
        title="FusionRAG API",
        description="Hybrid Retrieval (BM25 + FAISS + RRF) and Cross-Encoder Reranking RAG API",
        version="1.0.0",
    )
    app.state.pipeline = pipeline
    app.state.settings = cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token")
        token = authorization.split(" ", 1)[1].strip()
        try:
            payload = jwt.decode(token, cfg.jwt_secret, algorithms=[cfg.jwt_algorithm])
        except jwt.PyJWTError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc
        return {
            "email": payload["sub"],
            "name": payload.get("name", "Researcher"),
            "role": payload.get("role", "researcher"),
        }

    # --- Auth ---
    @app.post("/api/auth/login")
    def login(body: LoginRequest) -> dict[str, Any]:
        user = pipeline.db.get_user_by_email(body.email)
        if not user or not verify_password(body.password, user["password_hash"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
        token = create_access_token(user, cfg)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {"email": user["email"], "name": user["name"], "role": user["role"]},
        }

    @app.post("/api/auth/register")
    def register(body: RegisterRequest) -> dict[str, Any]:
        if pipeline.db.get_user_by_email(body.email):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")
        user = pipeline.db.create_user(body.email, body.name, body.password)
        token = create_access_token(user, cfg)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {"email": user["email"], "name": user["name"], "role": user["role"]},
        }

    @app.post("/api/auth/demo")
    def demo_login() -> dict[str, Any]:
        user = pipeline.db.get_user_by_email("demo@fusionrag.ai")
        if not user:
            user = pipeline.db.create_user("demo@fusionrag.ai", "Guest", "FusionRAG2026!")
        token = create_access_token(user, cfg)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {"email": user["email"], "name": user["name"], "role": user["role"]},
        }

    @app.get("/api/auth/me")
    def me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        return {"user": current_user}

    # --- Health & Settings ---
    @app.get("/api/health")
    def health() -> dict[str, Any]:
        stats = pipeline.db.get_stats()
        gemini_ready = bool(cfg.gemini_api_key and cfg.gemini_api_key != "your_gemini_api_key_here")
        groq_ready = bool(cfg.groq_api_key and cfg.groq_api_key != "your_groq_api_key_here")
        return {
            "status": "ok",
            "rag_active": stats["chunks"] > 0,
            "stats": stats,
            "llm_provider": cfg.llm_provider,
            "providers_configured": {"gemini": gemini_ready, "groq": groq_ready},
        }

    # --- Documents & Indexing ---
    @app.get("/api/documents")
    def list_documents(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        email = current_user["email"]
        return {
            "documents": pipeline.db.list_documents(user_email=email),
            "stats": pipeline.db.get_stats(user_email=email),
        }

    @app.post("/api/documents")
    async def upload_document(
        file: UploadFile = File(...),
        current_user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF files are supported.")

        email = current_user["email"]
        user_folder = re.sub(r"[^a-zA-Z0-9_-]+", "_", email.lower()).strip("_") or "user"
        user_dir = cfg.uploads_dir / user_folder
        user_dir.mkdir(parents=True, exist_ok=True)
        safe_name = sanitize_filename(file.filename)
        dest_path = user_dir / safe_name

        content = await file.read()
        if not content:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

        dest_path.write_bytes(content)
        try:
            doc_info = pipeline.ingest_pdf(dest_path, is_uploaded=True, owner_email=email)
        except Exception as exc:
            dest_path.unlink(missing_ok=True)
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

        return {"document": doc_info, "stats": pipeline.db.get_stats(user_email=email)}

    @app.get("/api/documents/{document_id}/pdf")
    def get_document_pdf(document_id: str) -> FileResponse:
        doc = pipeline.db.get_document(document_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        path = Path(doc["file_path"])
        if not path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PDF file missing on disk")
        return FileResponse(
            path=str(path),
            media_type="application/pdf",
            filename=doc["source_file"],
            content_disposition_type="inline",
        )

    @app.delete("/api/documents/{document_id}")
    def delete_document(
        document_id: str,
        current_user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        email = current_user["email"]
        if not pipeline.delete_document(document_id, user_email=email):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        return {"deleted": True, "stats": pipeline.db.get_stats(user_email=email)}

    @app.post("/api/index/build")
    def build_index(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        ingested = pipeline.sync_raw_directory()
        index_summary = pipeline.rebuild_indexes()
        return {
            "newly_ingested": ingested,
            "index_summary": index_summary,
            "stats": pipeline.db.get_stats(user_email=current_user["email"]),
        }

    # --- Query & Logs ---
    @app.post("/api/query")
    def query_rag(
        body: QueryRequest,
        current_user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        try:
            return pipeline.query(
                question=body.question.strip(),
                answer_format=body.answer_format,
                user_email=current_user["email"],
                provider_override=body.provider_override,
            )
        except (ValueError, LLMConfigError) as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    @app.get("/api/logs")
    def get_logs(
        limit: int = 25,
        current_user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        return {"logs": pipeline.db.list_query_logs(limit=limit, user_email=current_user["email"])}

    @app.delete("/api/logs")
    def clear_logs(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        deleted = pipeline.db.clear_query_logs(user_email=current_user["email"])
        return {"cleared": deleted}

    @app.delete("/api/logs/{log_id}")
    def delete_log(
        log_id: int,
        current_user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        if not pipeline.db.delete_query_log(log_id, user_email=current_user["email"]):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Log entry not found")
        return {"deleted": True}

    @app.post("/api/logs/{log_id}/feedback")
    def set_feedback(
        log_id: int,
        body: FeedbackRequest,
        current_user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        if not pipeline.db.update_feedback(log_id, body.feedback):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Log entry not found")
        return {"updated": True}

    # --- Benchmarks ---
    @app.get("/api/benchmarks")
    def get_benchmarks(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        eval_dir = cfg.evaluation_dir
        q_path = eval_dir / "final_100_questions.json"
        ablation_files = {
            "E1_BM25": eval_dir / "E1_BM25_100_results.json",
            "E2_Dense": eval_dir / "E2_Dense_100_results.json",
            "E3_RRF": eval_dir / "E3_RRF_100_results.json",
            "E4_FusionRAG": eval_dir / "E4_v5_100_FusionRAG_results.json",
        }
        computed_ablation: list[dict[str, Any]] = []
        if q_path.exists():
            questions = load_json(q_path)
            for name, rpath in ablation_files.items():
                if rpath.exists():
                    res = load_json(rpath)
                    metrics = evaluate_experiment_results(questions, res, k=5)
                    computed_ablation.append({"experiment": name, **metrics})

        return {
            "live_ablation": computed_ablation,
            "reference_e4_v5": REFERENCE_BENCHMARK,
            "recent_queries": pipeline.db.list_query_logs(limit=10),
        }

    # Serve built React frontend if present (for single-container deployment)
    frontend_dist = cfg.project_root / "frontend" / "dist"
    if frontend_dist.exists():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> FileResponse:
            candidate = frontend_dist / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(frontend_dist / "index.html"))

    return app


app = create_app()
