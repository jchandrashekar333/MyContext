---
title: MyContext
emoji: 📁
colorFrom: red
colorTo: gray
sdk: gradio
python_version: "3.11"
app_file: app.py
pinned: false
---

# MyContext: Hybrid Retrieval & Cited Document Assistant

A full-stack **Retrieval-Augmented Generation (RAG)** web app combining **BM25**, **FAISS Dense Retrieval (`BAAI/bge-small-en-v1.5`)**, **Reciprocal Rank Fusion (RRF)**, **Cross-Encoder Reranking (`ms-marco-MiniLM-L-6-v2`)** with reference-noise filtering, and **Gemini / Groq LLM generation** backed by **SQLite**, with per-account private uploads and page-level PDF citation inspection.

---

## Project Structure

```text
FusionRAG/
├── api/main.py                 # FastAPI server + static SPA serving
├── data/
│   ├── raw/                    # Place your DfAM PDFs here (uploads go to data/raw/uploads/)
│   ├── evaluation/             # Place final_100_questions.json & E1-E4 JSONs here
│   └── fusionrag.db            # Auto-created SQLite database (users, docs, chunks, logs)
├── indexes/                    # Auto-created BM25 (.pkl) & FAISS (.bin) indexes
├── src/
│   ├── config/settings.py      # E4-v5 frozen hyperparameters & env config
│   ├── db/database.py          # SQLite persistence layer
│   ├── ingestion/              # PyMuPDF extraction, text cleaning, 1200w/20w chunking
│   ├── retrieval/              # BM25, Dense FAISS, and RRF fusion
│   ├── reranking/              # Cross-Encoder + reference-section penalty
│   ├── generation/             # Grounded prompt builder + Gemini/Groq LLM client
│   ├── pipeline/fusionrag.py   # End-to-end orchestrator
│   └── evaluation/             # Fixed ablation metrics (Hit Rate, Precision@5, MRR, NDCG@5)
├── frontend/                   # React + TypeScript + Vite + Tailwind (Black & White UI)
├── tests/                      # pytest unit & API integration tests
├── Dockerfile                  # Optional single-container deployment (e.g., HF Spaces)
└── requirements.txt
```

---

## Quick Start (Local)

### 1. Configure Environment
Copy `.env.example` to `.env` and add your Gemini or Groq API key:
```powershell
Copy-Item .env.example .env
```

### 2. Add Your PDFs (Optional Before Startup)
Place your 20 DfAM PDFs inside `data/raw/` (or upload PDFs anytime through the web UI and click **Sync Folder**).

### 3. Run the Backend
```powershell
.\venv\Scripts\python.exe -m uvicorn api.main:app --reload --port 8000
```

### 4. Run the Frontend (in a second terminal)
```powershell
cd frontend
npm run dev
```
Open **http://localhost:5173** and click **Continue as Guest** (or register your own account to keep uploads and query history private).

---

## Run Tests & Fixed Evaluation

```powershell
# Unit & API tests
.\venv\Scripts\python.exe -m pytest -v

# Recompute corrected 100-question ablation table (requires data/evaluation/*.json)
.\venv\Scripts\python.exe -m src.evaluation.run_ablation
```
