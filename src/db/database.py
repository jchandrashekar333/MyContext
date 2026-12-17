from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored PBKDF2 salt$hash string."""
    try:
        salt, expected_digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(digest, expected_digest)


class Database:
    """SQLite persistence layer for users, documents, chunks, and query logs."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'researcher',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    source_file TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'indexed',
                    is_uploaded INTEGER NOT NULL DEFAULT 0,
                    owner_email TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chunk_id TEXT UNIQUE NOT NULL,
                    document_id TEXT NOT NULL,
                    source_file TEXT NOT NULL,
                    page_number INTEGER NOT NULL,
                    section TEXT NOT NULL DEFAULT '',
                    text TEXT NOT NULL,
                    word_count INTEGER NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(document_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS query_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_email TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answer_format TEXT NOT NULL DEFAULT 'direct',
                    answer TEXT NOT NULL,
                    confidence TEXT NOT NULL DEFAULT 'high',
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    retrieved_json TEXT NOT NULL DEFAULT '[]',
                    bm25_ms REAL NOT NULL DEFAULT 0,
                    dense_ms REAL NOT NULL DEFAULT 0,
                    rrf_ms REAL NOT NULL DEFAULT 0,
                    rerank_ms REAL NOT NULL DEFAULT 0,
                    llm_ms REAL NOT NULL DEFAULT 0,
                    total_ms REAL NOT NULL DEFAULT 0,
                    feedback INTEGER,
                    created_at TEXT NOT NULL
                );
                """
            )
            existing_cols = {
                r["name"] for r in conn.execute("PRAGMA table_info(documents)").fetchall()
            }
            if "owner_email" not in existing_cols:
                conn.execute("ALTER TABLE documents ADD COLUMN owner_email TEXT NOT NULL DEFAULT ''")

            existing = conn.execute("SELECT id FROM users WHERE email = ?", ("demo@fusionrag.ai",)).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO users (email, name, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
                    ("demo@fusionrag.ai", "Demo Researcher", hash_password("FusionRAG2026!"), "researcher", utc_now_iso()),
                )

    # --- Users ---
    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email.lower().strip(),)).fetchone()
            return dict(row) if row else None

    def create_user(self, email: str, name: str, password: str, role: str = "researcher") -> dict[str, Any]:
        clean_email = email.lower().strip()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO users (email, name, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
                (clean_email, name.strip() or clean_email.split("@")[0], hash_password(password), role, utc_now_iso()),
            )
        user = self.get_user_by_email(clean_email)
        assert user is not None
        return user

    # --- Documents & Chunks ---
    def upsert_document(
        self,
        document_id: str,
        title: str,
        source_file: str,
        file_path: str,
        file_size_bytes: int,
        page_count: int,
        chunk_count: int,
        status: str = "indexed",
        is_uploaded: bool = True,
        owner_email: str = "",
    ) -> None:
        clean_owner = owner_email.lower().strip()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    document_id, title, source_file, file_path, file_size_bytes,
                    page_count, chunk_count, status, is_uploaded, owner_email, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    title = excluded.title,
                    source_file = excluded.source_file,
                    file_path = excluded.file_path,
                    file_size_bytes = excluded.file_size_bytes,
                    page_count = excluded.page_count,
                    chunk_count = excluded.chunk_count,
                    status = excluded.status,
                    is_uploaded = excluded.is_uploaded,
                    owner_email = excluded.owner_email
                """,
                (
                    document_id,
                    title,
                    source_file,
                    file_path,
                    file_size_bytes,
                    page_count,
                    chunk_count,
                    status,
                    1 if is_uploaded else 0,
                    clean_owner,
                    utc_now_iso(),
                ),
            )

    def replace_document_chunks(self, document_id: str, chunks: list[dict[str, Any]]) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
            conn.executemany(
                """
                INSERT INTO chunks (chunk_id, document_id, source_file, page_number, section, text, word_count)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c["chunk_id"],
                        c["document_id"],
                        c["source_file"],
                        int(c["page_number"]),
                        c.get("section", ""),
                        c["text"],
                        int(c["word_count"]),
                    )
                    for c in chunks
                ],
            )

    def list_documents(self, user_email: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if user_email is not None:
                clean_email = user_email.lower().strip()
                rows = conn.execute(
                    "SELECT * FROM documents WHERE owner_email = '' OR owner_email = ? ORDER BY created_at DESC, id DESC",
                    (clean_email,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC, id DESC").fetchall()
            return [dict(r) for r in rows]

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone()
            return dict(row) if row else None

    def delete_document(self, document_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
            return cur.rowcount > 0

    def get_all_chunks_ordered(self) -> list[dict[str, Any]]:
        """Return all chunks in deterministic order aligned with FAISS & BM25 indexes."""
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM chunks ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def get_stats(self, user_email: str | None = None) -> dict[str, Any]:
        with self.connect() as conn:
            if user_email is not None:
                clean_email = user_email.lower().strip()
                doc_count = conn.execute(
                    "SELECT COUNT(*) FROM documents WHERE owner_email = '' OR owner_email = ?",
                    (clean_email,),
                ).fetchone()[0]
                chunk_count = conn.execute(
                    """
                    SELECT COUNT(*) FROM chunks c
                    JOIN documents d ON d.document_id = c.document_id
                    WHERE d.owner_email = '' OR d.owner_email = ?
                    """,
                    (clean_email,),
                ).fetchone()[0]
                query_count = conn.execute(
                    "SELECT COUNT(*) FROM query_logs WHERE user_email = ?",
                    (clean_email,),
                ).fetchone()[0]
                avg_retrieval = conn.execute(
                    "SELECT AVG(bm25_ms + dense_ms + rrf_ms + rerank_ms) FROM query_logs WHERE user_email = ?",
                    (clean_email,),
                ).fetchone()[0]
            else:
                doc_count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
                chunk_count = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
                query_count = conn.execute("SELECT COUNT(*) FROM query_logs").fetchone()[0]
                avg_retrieval = conn.execute(
                    "SELECT AVG(bm25_ms + dense_ms + rrf_ms + rerank_ms) FROM query_logs"
                ).fetchone()[0]
            return {
                "documents": int(doc_count),
                "chunks": int(chunk_count),
                "queries": int(query_count),
                "avg_retrieval_ms": round(float(avg_retrieval), 1) if avg_retrieval is not None else 0.0,
            }

    # --- Query Logs ---
    def insert_query_log(
        self,
        user_email: str,
        question: str,
        answer_format: str,
        answer: str,
        confidence: str,
        citations: list[dict[str, Any]],
        retrieved: list[dict[str, Any]],
        timing_ms: dict[str, float],
    ) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO query_logs (
                    user_email, question, answer_format, answer, confidence,
                    citations_json, retrieved_json,
                    bm25_ms, dense_ms, rrf_ms, rerank_ms, llm_ms, total_ms, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_email,
                    question,
                    answer_format,
                    answer,
                    confidence,
                    json.dumps(citations),
                    json.dumps(retrieved),
                    float(timing_ms.get("bm25_ms", 0.0)),
                    float(timing_ms.get("dense_ms", 0.0)),
                    float(timing_ms.get("rrf_ms", 0.0)),
                    float(timing_ms.get("rerank_ms", 0.0)),
                    float(timing_ms.get("llm_ms", 0.0)),
                    float(timing_ms.get("total_ms", 0.0)),
                    utc_now_iso(),
                ),
            )
            assert cur.lastrowid is not None
            return int(cur.lastrowid)

    def list_query_logs(self, limit: int = 30, user_email: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if user_email is not None:
                rows = conn.execute(
                    "SELECT * FROM query_logs WHERE user_email = ? ORDER BY id DESC LIMIT ?",
                    (user_email.lower().strip(), limit),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM query_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for row in rows:
                d = dict(row)
                d["citations"] = json.loads(d.pop("citations_json", "[]"))
                d["retrieved"] = json.loads(d.pop("retrieved_json", "[]"))
                out.append(d)
            return out

    def update_feedback(self, log_id: int, feedback: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("UPDATE query_logs SET feedback = ? WHERE id = ?", (feedback, log_id))
            return cur.rowcount > 0

    def clear_query_logs(self, user_email: str | None = None) -> int:
        with self.connect() as conn:
            if user_email is not None:
                cur = conn.execute(
                    "DELETE FROM query_logs WHERE user_email = ?",
                    (user_email.lower().strip(),),
                )
            else:
                cur = conn.execute("DELETE FROM query_logs")
            return cur.rowcount

    def delete_query_log(self, log_id: int, user_email: str | None = None) -> bool:
        with self.connect() as conn:
            if user_email is not None:
                cur = conn.execute(
                    "DELETE FROM query_logs WHERE id = ? AND user_email = ?",
                    (log_id, user_email.lower().strip()),
                )
            else:
                cur = conn.execute("DELETE FROM query_logs WHERE id = ?", (log_id,))
            return cur.rowcount > 0
