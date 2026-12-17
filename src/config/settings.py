from __future__ import annotations

from pathlib import Path
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Centralized FusionRAG configuration matching SDLC E4-v5 parameters."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Paths
    project_root: Path = PROJECT_ROOT
    data_dir: Path = PROJECT_ROOT / "data"
    raw_dir: Path = PROJECT_ROOT / "data" / "raw"
    uploads_dir: Path = PROJECT_ROOT / "data" / "raw" / "uploads"
    processed_dir: Path = PROJECT_ROOT / "data" / "processed"
    evaluation_dir: Path = PROJECT_ROOT / "data" / "evaluation"
    db_path: Path = PROJECT_ROOT / "data" / "fusionrag.db"
    bm25_index_path: Path = PROJECT_ROOT / "indexes" / "bm25" / "bm25_index.pkl"
    faiss_index_path: Path = PROJECT_ROOT / "indexes" / "dense" / "faiss_index.bin"

    # Chunking (frozen E4-v5 parameters)
    chunk_size_words: int = 1200
    chunk_overlap_words: int = 20
    min_chunk_words: int = 30

    # Retrieval & Reranking (frozen E4-v5 parameters)
    bm25_top_k: int = 10
    dense_top_k: int = 10
    rrf_k: int = 60
    rrf_top_k: int = 10
    final_context_k: int = 5
    reference_penalty: float = 0.5
    max_chars_per_chunk: int = 2200
    max_llm_chars_per_chunk: int = 5000

    # Models
    embedding_model_name: str = "BAAI/bge-small-en-v1.5"
    cross_encoder_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # LLM Providers
    llm_provider: Literal["gemini", "groq"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    llm_temperature: float = 0.0
    llm_max_tokens: int = 700

    # Auth
    jwt_secret: str = "fusionrag-local-dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 72

    def ensure_directories(self) -> None:
        """Create required data and index directories if missing."""
        for path in [
            self.data_dir,
            self.raw_dir,
            self.uploads_dir,
            self.processed_dir,
            self.evaluation_dir,
            self.bm25_index_path.parent,
            self.faiss_index_path.parent,
        ]:
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
