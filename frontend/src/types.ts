export type AnswerFormat = "direct" | "checklist" | "table";

export interface User {
  email: string;
  name: string;
  role: string;
}

export interface DocumentItem {
  id: number;
  document_id: string;
  title: string;
  source_file: string;
  file_path: string;
  file_size_bytes: number;
  page_count: number;
  chunk_count: number;
  status: string;
  is_uploaded: number;
  created_at: string;
}

export interface CorpusStats {
  documents: number;
  chunks: number;
  queries: number;
  avg_retrieval_ms: number;
}

export interface CitationItem {
  rank: number;
  chunk_id: string;
  document_id: string;
  source_file: string;
  page_number: number;
  cross_encoder_score: number;
  reference_penalty: number;
  adjusted_score: number;
  rrf_score: number;
  bm25_rank: number | null;
  dense_rank: number | null;
  text: string;
}

export interface TimingMs {
  bm25_ms: number;
  dense_ms: number;
  rrf_ms: number;
  rerank_ms: number;
  llm_ms: number;
  total_ms: number;
}

export interface QueryResponse {
  log_id: number;
  question: string;
  answer_format: AnswerFormat;
  answer: string;
  confidence: "high" | "medium" | "low" | "insufficient";
  llm_provider: string;
  llm_model: string;
  llm_error: string | null;
  rrf_candidate_count: number;
  citations: CitationItem[];
  timing_ms: TimingMs;
}

export interface SettingsData {
  llm_provider: "gemini" | "groq";
  gemini_model: string;
  groq_model: string;
  gemini_configured: boolean;
  groq_configured: boolean;
  bm25_top_k: number;
  dense_top_k: number;
  rrf_k: number;
  rrf_top_k: number;
  final_context_k: number;
  reference_penalty: number;
  embedding_model: string;
  cross_encoder: string;
}

export interface LogEntry {
  id: number;
  user_email: string;
  question: string;
  answer_format: AnswerFormat;
  answer: string;
  confidence: "high" | "medium" | "low" | "insufficient";
  citations: CitationItem[];
  bm25_ms: number;
  dense_ms: number;
  rrf_ms: number;
  rerank_ms: number;
  llm_ms: number;
  total_ms: number;
  feedback: number | null;
  created_at: string;
}

export interface BenchmarkData {
  live_ablation: Array<{
    experiment: string;
    evaluated_questions: number;
    document_hit_rate: number;
    document_precision_at_k: number;
    page_hit_rate: number;
    mrr: number;
    ndcg_at_k: number;
    avg_retrieval_seconds: number | null;
    avg_generation_seconds: number | null;
    avg_total_seconds: number | null;
  }>;
  reference_e4_v5: {
    source: string;
    dataset_size: number;
    pipeline_summary: {
      document_hit_rate: number;
      faithfulness_proxy_bge: number;
      answer_relevancy_proxy_bge: number;
      avg_retrieval_seconds: number;
      avg_generation_seconds: number;
      avg_total_seconds: number;
    };
    topic_breakdown: Array<{
      topic: string;
      correct: number;
      total: number;
      hit_rate: number;
    }>;
    note: string;
  };
  recent_queries: LogEntry[];
}
