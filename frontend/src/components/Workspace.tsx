import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Check,
  Copy,
  Database,
  FileText,
  History,
  LogOut,
  Moon,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  Send,
  Settings,
  Sun,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "../api";
import { Mascot } from "./Mascot";
import type {
  AnswerFormat,
  CitationItem,
  CorpusStats,
  DocumentItem,
  LogEntry,
  QueryResponse,
  User,
} from "../types";
import { MarkdownText } from "./MarkdownText";
import { SettingsModal } from "./SettingsModal";

interface WorkspaceProps {
  user: User;
  onLogout: () => void;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  format?: AnswerFormat;
  result?: QueryResponse;
  feedback?: 1 | -1 | null;
}

const STARTER_PROMPTS = [
  "What factors influence surface roughness in laser powder bed fusion?",
  "How does build orientation affect residual stress and support structures?",
  "Compare SLM and EBM metal additive manufacturing processes.",
  "What design rules minimize overhang support structures in DfAM?",
];

const UPLOAD_STEPS = [
  "Uploading PDF...",
  "Reading document pages...",
  "Preparing searchable index...",
  "Finalizing document...",
];

const ASK_STEPS = [
  "Searching your documents...",
  "Reranking best passages...",
  "Verifying citations & writing answer...",
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function getPrimaryCitations(answer: string, citations: CitationItem[]): CitationItem[] {
  const referenced = citations.filter((c) => answer.includes(c.source_file));
  if (referenced.length > 0) return referenced;
  return citations.slice(0, 3);
}

interface GroupedCitation {
  sourceFile: string;
  pages: CitationItem[];
}

function groupCitationsByFile(answer: string, citations: CitationItem[]): GroupedCitation[] {
  const primary = getPrimaryCitations(answer, citations);
  const groups = new Map<string, CitationItem[]>();
  for (const item of primary) {
    const existing = groups.get(item.source_file) ?? [];
    if (!existing.some((p) => p.page_number === item.page_number)) {
      existing.push(item);
    }
    groups.set(item.source_file, existing);
  }
  return Array.from(groups.entries()).map(([sourceFile, pages]) => ({
    sourceFile,
    pages: pages.sort((a, b) => a.page_number - b.page_number),
  }));
}

export function Workspace({ user, onLogout }: WorkspaceProps) {
  const [searchDoc, setSearchDoc] = useState("");
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [stats, setStats] = useState<CorpusStats>({
    documents: 0,
    chunks: 0,
    queries: 0,
    avg_retrieval_ms: 0,
  });
  const [logs, setLogs] = useState<LogEntry[]>([]);

  // Upload & indexing state
  const [uploading, setUploading] = useState(false);
  const [uploadStepIdx, setUploadStepIdx] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Evidence Inspector state (right pane flips when clicking a citation)
  const [inspectedCitation, setInspectedCitation] = useState<CitationItem | null>(null);
  const [rightPanelOpen, setRightPanelOpen] = useState(true);

  // Chat state
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const answerFormat: AnswerFormat = "direct";
  const [asking, setAsking] = useState(false);
  const [askStepIdx, setAskStepIdx] = useState(0);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [pendingDeleteDoc, setPendingDeleteDoc] = useState<DocumentItem | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">(() =>
    localStorage.getItem("mycontext_theme") === "dark" ? "dark" : "light"
  );
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  function toggleTheme() {
    setTheme((prev) => {
      const next = prev === "dark" ? "light" : "dark";
      localStorage.setItem("mycontext_theme", next);
      return next;
    });
  }

  const loadWorkspaceData = useCallback(async () => {
    try {
      const [docsRes, logsRes] = await Promise.all([
        api.listDocuments(),
        api.listLogs(15),
      ]);
      setDocuments(docsRes.documents);
      setStats(docsRes.stats);
      setLogs(logsRes.logs);
    } catch {
      // handled gracefully on individual actions
    }
  }, []);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, asking]);

  useEffect(() => {
    if (!uploading) return;
    setUploadStepIdx(0);
    const id = window.setInterval(() => {
      setUploadStepIdx((prev) => Math.min(prev + 1, UPLOAD_STEPS.length - 1));
    }, 900);
    return () => window.clearInterval(id);
  }, [uploading]);

  useEffect(() => {
    if (!asking) return;
    setAskStepIdx(0);
    const id = window.setInterval(() => {
      setAskStepIdx((prev) => Math.min(prev + 1, ASK_STEPS.length - 1));
    }, 1500);
    return () => window.clearInterval(id);
  }, [asking]);

  async function handleFileUpload(files: FileList | null) {
    if (!files || files.length === 0) return;
    setUploadError(null);
    setUploading(true);
    try {
      for (const file of Array.from(files)) {
        await api.uploadDocument(file);
      }
      await loadWorkspaceData();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function confirmDeleteDocument() {
    if (!pendingDeleteDoc) return;
    setDeleting(true);
    try {
      await api.deleteDocument(pendingDeleteDoc.document_id);
      if (inspectedCitation?.document_id === pendingDeleteDoc.document_id) {
        setInspectedCitation(null);
      }
      setPendingDeleteDoc(null);
      await loadWorkspaceData();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setDeleting(false);
    }
  }

  async function handleSyncIndexes() {
    setUploadError(null);
    await api.rebuildIndexes();
    await loadWorkspaceData();
  }

  async function handleAsk(promptText?: string) {
    const q = (promptText ?? question).trim();
    if (!q || asking) return;
    if (!promptText) setQuestion("");

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: q,
      format: answerFormat,
    };
    setMessages((prev) => [...prev, userMsg]);
    setAsking(true);

    try {
      const res = await api.query(q, answerFormat);
      const botMsg: ChatMessage = {
        id: `a-${res.log_id}`,
        role: "assistant",
        content: res.answer,
        format: res.answer_format,
        result: res,
        feedback: null,
      };
      setMessages((prev) => [...prev, botMsg]);
      await loadWorkspaceData();
    } catch (err) {
      const errMsg: ChatMessage = {
        id: `e-${Date.now()}`,
        role: "assistant",
        content: err instanceof Error ? err.message : "Query failed",
      };
      setMessages((prev) => [...prev, errMsg]);
    } finally {
      setAsking(false);
    }
  }

  function inspectCitation(c: CitationItem) {
    setInspectedCitation(c);
    setRightPanelOpen(true);
  }

  function loadHistoryItem(entry: LogEntry) {
    const restoredResult: QueryResponse = {
      log_id: entry.id,
      question: entry.question,
      answer_format: entry.answer_format,
      answer: entry.answer,
      confidence: entry.confidence,
      llm_provider: "",
      llm_model: "",
      llm_error: null,
      rrf_candidate_count: entry.citations.length,
      citations: entry.citations,
      timing_ms: {
        bm25_ms: entry.bm25_ms,
        dense_ms: entry.dense_ms,
        rrf_ms: entry.rrf_ms,
        rerank_ms: entry.rerank_ms,
        llm_ms: entry.llm_ms,
        total_ms: entry.total_ms,
      },
    };
    setMessages([
      { id: `hu-${entry.id}`, role: "user", content: entry.question, format: entry.answer_format },
      {
        id: `ha-${entry.id}`,
        role: "assistant",
        content: entry.answer,
        format: entry.answer_format,
        result: restoredResult,
        feedback: (entry.feedback as 1 | -1 | null) ?? null,
      },
    ]);
    setInspectedCitation(null);
  }

  async function handleFeedback(msgId: string, logId: number, val: 1 | -1) {
    setMessages((prev) => prev.map((m) => (m.id === msgId ? { ...m, feedback: val } : m)));
    try {
      await api.sendFeedback(logId, val);
    } catch {
      // ignore
    }
  }

  function handleCopy(msg: ChatMessage) {
    const cites =
      msg.result?.citations
        ?.map((c) => `- ${c.source_file} (Page ${c.page_number})`)
        .join("\n") || "";
    const text = cites ? `${msg.content}\n\nSources:\n${cites}` : msg.content;
    navigator.clipboard.writeText(text);
    setCopiedId(msg.id);
    window.setTimeout(() => setCopiedId(null), 1800);
  }

  const filteredDocs = documents.filter((d) => {
    if (searchDoc && !d.source_file.toLowerCase().includes(searchDoc.toLowerCase())) return false;
    return true;
  });

  return (
    <div
      className={`${
        theme === "dark" ? "dark" : ""
      } min-h-screen lg:h-screen w-screen bg-[#FAFAFA] dark:bg-[#111111] text-neutral-950 dark:text-neutral-100 flex flex-col lg:flex-row lg:overflow-hidden`}
    >
      {/* 1. LEFT SIDEBAR (19% width on desktop, seamless with unified top header) */}
      <aside className="w-full lg:w-[19%] lg:min-w-[210px] shrink-0 flex flex-col justify-between">
        <div className="px-4 pb-4 space-y-5 lg:overflow-y-auto">
          {/* Brand + User (aligned with h-14 top header) */}
          <div className="h-14 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Mascot alt="MyContext" className="w-8 h-8" />
              <span className="text-sm font-semibold tracking-tight">MyContext</span>
            </div>
            <button
              type="button"
              onClick={onLogout}
              title="Sign out"
              className="p-1.5 rounded-lg text-neutral-500 dark:text-neutral-400 hover:text-black dark:hover:text-white hover:bg-neutral-200/70 dark:hover:bg-neutral-800 transition cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="px-2.5 py-2 rounded-xl bg-white dark:bg-[#161616] border border-neutral-200 dark:border-neutral-800">
            <div className="text-xs font-medium text-neutral-900 dark:text-neutral-100 truncate">
              {user.email === "demo@fusionrag.ai" ? "Guest" : user.name}
            </div>
            <div className="text-[11px] text-neutral-500 dark:text-neutral-400 truncate">
              {user.email === "demo@fusionrag.ai" ? "Guest session" : user.email}
            </div>
          </div>

          {/* Knowledge Base */}
          <div className="space-y-1">
            <div className="px-2 text-[10px] font-semibold uppercase tracking-wider text-neutral-400 dark:text-neutral-500">
              Knowledge Base
            </div>
            <button
              type="button"
              onClick={() => {
                setInspectedCitation(null);
                setRightPanelOpen(true);
              }}
              className={`w-full flex items-center justify-between px-3 py-2 rounded-lg text-xs transition cursor-pointer ${
                !inspectedCitation
                  ? "bg-black dark:bg-white text-white dark:text-black font-medium"
                  : "text-neutral-700 dark:text-neutral-300 hover:bg-neutral-200/60 dark:hover:bg-neutral-800"
              }`}
            >
              <span className="flex items-center gap-2">
                <Database className="w-3.5 h-3.5" />
                All Documents
              </span>
              <span className="font-mono-code text-[11px]">{documents.length}</span>
            </button>
          </div>

          {/* Recent Queries */}
          <div className="space-y-1.5">
            <div className="px-2 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-neutral-400 dark:text-neutral-500">
              <span className="flex items-center gap-1.5">
                <History className="w-3 h-3" />
                Recent Queries
              </span>
              {logs.length > 0 && (
                <button
                  type="button"
                  onClick={async () => {
                    await api.clearLogs();
                    setLogs([]);
                  }}
                  className="text-[10px] font-medium normal-case tracking-normal text-neutral-400 dark:text-neutral-500 hover:text-black dark:hover:text-white transition cursor-pointer"
                >
                  Clear
                </button>
              )}
            </div>
            {logs.length === 0 ? (
              <div className="px-2 text-[11px] text-neutral-400 dark:text-neutral-500">No queries logged yet.</div>
            ) : (
              <div className="space-y-1">
                {logs.slice(0, 6).map((entry) => (
                  <div
                    key={entry.id}
                    onClick={() => loadHistoryItem(entry)}
                    className="group flex items-center justify-between gap-1 px-2.5 py-1.5 rounded-lg text-[11px] text-neutral-600 dark:text-neutral-400 hover:bg-neutral-200/60 dark:hover:bg-neutral-800 hover:text-black dark:hover:text-white transition cursor-pointer"
                    title={entry.question}
                  >
                    <span className="truncate">{entry.question}</span>
                    <button
                      type="button"
                      onClick={async (e) => {
                        e.stopPropagation();
                        await api.deleteLog(entry.id);
                        setLogs((prev) => prev.filter((item) => item.id !== entry.id));
                      }}
                      title="Delete query"
                      className="opacity-0 group-hover:opacity-100 shrink-0 p-0.5 rounded text-neutral-400 hover:text-black dark:hover:text-white hover:bg-neutral-300/60 dark:hover:bg-neutral-700 transition cursor-pointer"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Bottom Settings */}
        <div className="p-3">
          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-neutral-700 dark:text-neutral-300 hover:bg-neutral-200/70 dark:hover:bg-neutral-800 hover:text-black dark:hover:text-white transition cursor-pointer"
          >
            <Settings className="w-3.5 h-3.5" />
            Settings
          </button>
        </div>
      </aside>

      {/* UNIFIED RIGHT SHELL: Seamless Top Header + Curved Panels */}
      <div className="flex-1 min-w-0 min-h-0 flex flex-col px-2.5 pb-2.5 lg:pl-0">
        {/* Seamless Top Header Row (joins cleanly with left sidebar — no divider lines) */}
        <header className="h-14 flex items-center gap-2.5 shrink-0">
          {/* Assistant Top Bar */}
          <div className="flex-1 min-w-0 px-2 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="min-w-0">
                <div className="text-xs font-semibold truncate">Assistant</div>
                <div className="flex items-center gap-1.5 text-[11px] text-neutral-500 dark:text-neutral-400">
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      stats.chunks > 0 ? "bg-black dark:bg-white" : "bg-neutral-300 dark:bg-neutral-700"
                    }`}
                  />
                  <span>{stats.chunks > 0 ? "Ready" : "Awaiting Documents"}</span>
                </div>
              </div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={toggleTheme}
                title={theme === "dark" ? "Switch to white mode" : "Switch to black mode"}
                className="p-1.5 rounded-lg text-neutral-500 dark:text-neutral-400 hover:text-black dark:hover:text-white hover:bg-neutral-200/60 dark:hover:bg-neutral-800 transition cursor-pointer"
              >
                {theme === "dark" ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMessages([]);
                  setInspectedCitation(null);
                }}
                className="inline-flex items-center gap-1 text-xs text-neutral-600 dark:text-neutral-300 hover:text-black dark:hover:text-white px-2.5 py-1 rounded-lg hover:bg-neutral-200/60 dark:hover:bg-neutral-800 transition cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                New Chat
              </button>
              {!rightPanelOpen && (
                <button
                  type="button"
                  onClick={() => setRightPanelOpen(true)}
                  title="Show Upload Knowledge panel"
                  className="inline-flex items-center gap-1.5 text-xs text-neutral-700 dark:text-neutral-200 hover:text-black dark:hover:text-white px-2.5 py-1 rounded-lg border border-neutral-200 dark:border-neutral-800 hover:border-black dark:hover:border-white transition cursor-pointer"
                >
                  <PanelRightOpen className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Documents ({documents.length})</span>
                </button>
              )}
            </div>
          </div>

          {/* Right Panel Top Bar (aligned over Upload Knowledge / Evidence Inspector) */}
          {rightPanelOpen && (
            <div className="hidden lg:flex lg:w-[32%] lg:min-w-[300px] shrink-0 px-2 items-center justify-between gap-2">
              {inspectedCitation ? (
                <>
                  <button
                    type="button"
                    onClick={() => setInspectedCitation(null)}
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-neutral-700 dark:text-neutral-300 hover:text-black dark:hover:text-white cursor-pointer"
                  >
                    <ArrowLeft className="w-3.5 h-3.5" />
                    Back to Knowledge Base
                  </button>
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] font-mono-code bg-black dark:bg-white text-white dark:text-black px-2.5 py-0.5 rounded-full">
                      Page {inspectedCitation.page_number}
                    </span>
                    <button
                      type="button"
                      onClick={() => setRightPanelOpen(false)}
                      title="Collapse panel"
                      className="p-1.5 rounded-lg text-neutral-500 dark:text-neutral-400 hover:text-black dark:hover:text-white hover:bg-neutral-200/60 dark:hover:bg-neutral-800 transition cursor-pointer"
                    >
                      <PanelRightClose className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <h2 className="text-sm font-semibold">Upload Knowledge</h2>
                  <button
                    type="button"
                    onClick={() => setRightPanelOpen(false)}
                    title="Collapse panel"
                    className="p-1.5 rounded-lg text-neutral-500 dark:text-neutral-400 hover:text-black dark:hover:text-white hover:bg-neutral-200/60 dark:hover:bg-neutral-800 transition cursor-pointer"
                  >
                    <PanelRightClose className="w-3.5 h-3.5" />
                  </button>
                </>
              )}
            </div>
          )}
        </header>

        {/* Curved Workspace Cards */}
        <div className="flex-1 min-h-0 flex flex-col lg:flex-row gap-2.5">
          {/* 2. MIDDLE PANEL — AI ASSISTANT */}
          <section className="flex-1 min-w-0 min-h-[70vh] lg:min-h-0 flex flex-col bg-[#FCFCFC] dark:bg-[#0B0B0B] rounded-2xl border border-neutral-200 dark:border-neutral-800 overflow-hidden">

        {/* Chat Thread */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5 bg-[#FCFCFC] dark:bg-[#0B0B0B] min-h-0">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center max-w-lg mx-auto text-center space-y-5 py-8">
              <Mascot
                alt="MyContext Mascot"
                className="w-24 h-24"
              />
              <div className="space-y-1.5">
                <h3 className="text-base font-semibold dark:text-white">Ask across your documents</h3>
                <p className="text-xs text-neutral-500 dark:text-neutral-400 leading-relaxed">
                  Get accurate, evidence-backed answers directly from your uploaded PDFs
                  with clickable page citations.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full">
                {STARTER_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => handleAsk(p)}
                    className="text-left p-3 rounded-xl bg-white dark:bg-[#141414] border border-neutral-200 dark:border-neutral-800 hover:border-black dark:hover:border-white text-xs text-neutral-700 dark:text-neutral-300 hover:text-black dark:hover:text-white transition cursor-pointer"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) =>
              msg.role === "user" ? (
                <div key={msg.id} className="flex justify-end">
                  <div className="bg-black dark:bg-[#222222] text-white dark:text-neutral-100 dark:border dark:border-neutral-700/80 text-xs sm:text-sm px-4 py-2.5 rounded-2xl rounded-tr-sm max-w-[80%] leading-relaxed">
                    {msg.content}
                  </div>
                </div>
              ) : (
                <div
                  key={msg.id}
                  className="bg-white dark:bg-[#141414] border border-neutral-200 dark:border-neutral-800 rounded-2xl p-4 sm:p-5 space-y-3"
                >
                  {/* Answer Text */}
                  <MarkdownText content={msg.content} />

                  {/* Citations grouped by document (hidden on insufficient evidence) */}
                  {msg.result &&
                    msg.result.confidence !== "insufficient" &&
                    msg.result.citations.length > 0 && (
                    <div className="flex flex-col gap-1.5 pt-1">
                      {groupCitationsByFile(msg.content, msg.result.citations).map((group) => (
                        <div
                          key={group.sourceFile}
                          className="inline-flex flex-wrap items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-neutral-50 dark:bg-[#0B0B0B] border border-neutral-200 dark:border-neutral-800 text-[11px] font-mono-code w-fit max-w-full"
                        >
                          <span className="inline-flex items-center gap-1 text-neutral-700 dark:text-neutral-300 truncate max-w-[260px]">
                            <FileText className="w-3 h-3 text-neutral-500 shrink-0" />
                            <span className="truncate">{group.sourceFile}</span>
                          </span>
                          <div className="flex flex-wrap items-center gap-1">
                            {group.pages.map((c) => {
                              const selected = inspectedCitation?.chunk_id === c.chunk_id;
                              return (
                                <button
                                  key={c.chunk_id}
                                  type="button"
                                  onClick={() => inspectCitation(c)}
                                  className={`px-2 py-0.5 rounded-md border transition cursor-pointer ${
                                    selected
                                      ? "bg-black dark:bg-white text-white dark:text-black border-black dark:border-white"
                                      : "bg-white dark:bg-[#161616] text-neutral-800 dark:text-neutral-200 border-neutral-200 dark:border-neutral-700 hover:border-black dark:hover:border-white"
                                  }`}
                                >
                                  p.{c.page_number}
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Footer: Latency & Actions */}
                  {msg.result && (
                    <div className="pt-2 border-t border-neutral-100 dark:border-neutral-800 flex flex-wrap items-center justify-between gap-2 text-[11px] text-neutral-500 dark:text-neutral-400">
                      <span className="font-mono-code">
                        {(msg.result.timing_ms.total_ms / 1000).toFixed(1)}s
                      </span>

                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleCopy(msg)}
                          className="p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 text-neutral-500 dark:text-neutral-400 hover:text-black dark:hover:text-white cursor-pointer"
                          title="Copy answer & citations"
                        >
                          {copiedId === msg.id ? (
                            <Check className="w-3.5 h-3.5" />
                          ) : (
                            <Copy className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleFeedback(msg.id, msg.result!.log_id, 1)}
                          className={`p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 cursor-pointer ${
                            msg.feedback === 1 ? "text-black dark:text-white" : "text-neutral-400 dark:text-neutral-500"
                          }`}
                        >
                          <ThumbsUp className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleFeedback(msg.id, msg.result!.log_id, -1)}
                          className={`p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 cursor-pointer ${
                            msg.feedback === -1 ? "text-black dark:text-white" : "text-neutral-400 dark:text-neutral-500"
                          }`}
                        >
                          <ThumbsDown className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )
            )
          )}

          {asking && (
            <div className="bg-white dark:bg-[#141414] border border-neutral-200 dark:border-neutral-800 rounded-2xl p-4 text-xs text-neutral-600 dark:text-neutral-300 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <Mascot
                  alt="Searching"
                  searching
                  className="w-8 h-8"
                />
                <span>{ASK_STEPS[askStepIdx]}</span>
              </div>
              <div className="flex items-center gap-1 shrink-0" aria-hidden="true">
                {ASK_STEPS.map((step, i) => (
                  <span
                    key={step}
                    className={`w-1.5 h-1.5 rounded-full transition-colors ${
                      i <= askStepIdx
                        ? "bg-black dark:bg-white"
                        : "bg-neutral-200 dark:bg-neutral-700"
                    }`}
                  />
                ))}
              </div>
            </div>
          )}
          <div ref={chatEndRef} />
        </div>

        {/* Bottom Composer */}
        <div className="px-6 pt-2 pb-4 bg-[#FCFCFC] dark:bg-[#0B0B0B] space-y-2 shrink-0">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleAsk();
            }}
            className="flex items-center gap-2.5 border border-neutral-300 dark:border-neutral-800 focus-within:border-black dark:focus-within:border-white bg-white dark:bg-[#141414] rounded-2xl px-3.5 py-2.5 shadow-[0_2px_10px_rgba(0,0,0,0.04)] dark:shadow-none transition"
          >
            <Mascot
              variant="mono"
              alt="Ask MyContext"
              searching={asking || Boolean(question.trim())}
              className="w-7 h-7"
            />
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a question about your documents..."
              className="flex-1 text-xs sm:text-sm bg-transparent focus:outline-none text-neutral-950 dark:text-neutral-100 placeholder-neutral-400 dark:placeholder-neutral-500"
            />
            <button
              type="submit"
              disabled={!question.trim() || asking}
              className="p-2 rounded-lg bg-black dark:bg-white text-white dark:text-black hover:bg-neutral-800 dark:hover:bg-neutral-200 disabled:opacity-30 transition cursor-pointer"
            >
              <Send className="w-3.5 h-3.5" />
            </button>
          </form>
          <div className="text-[10px] text-center text-neutral-400 dark:text-neutral-500">
            Answers are grounded in your documents. Click any citation to inspect the PDF page.
          </div>
        </div>
      </section>

      {/* 3. RIGHT PANEL (32% width on desktop, collapsible, curved card) — UPLOAD KNOWLEDGE / EVIDENCE INSPECTOR */}
      {rightPanelOpen && (
        <section className="w-full lg:w-[32%] lg:min-w-[300px] shrink-0 flex flex-col min-h-0 bg-white dark:bg-[#0B0B0B] rounded-2xl border border-neutral-200 dark:border-neutral-800 overflow-hidden">
          {inspectedCitation ? (
            /* EVIDENCE INSPECTOR MODE */
            <div className="flex flex-col h-full min-h-0">
              <div className="lg:hidden h-12 px-5 border-b border-neutral-200 dark:border-neutral-800 flex items-center justify-between gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => setInspectedCitation(null)}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-neutral-700 dark:text-neutral-300 hover:text-black dark:hover:text-white cursor-pointer"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  Back to Knowledge Base
                </button>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] font-mono-code bg-black dark:bg-white text-white dark:text-black px-2.5 py-0.5 rounded-full">
                    Page {inspectedCitation.page_number}
                  </span>
                  <button
                    type="button"
                    onClick={() => setRightPanelOpen(false)}
                    title="Collapse panel"
                    className="p-1.5 rounded-lg text-neutral-500 dark:text-neutral-400 hover:text-black dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800 transition cursor-pointer"
                  >
                    <PanelRightClose className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              <div className="p-5 space-y-4 overflow-y-auto flex-1 min-h-0">
                <div>
                  <div className="text-[11px] font-mono-code text-neutral-500 dark:text-neutral-400">
                    {inspectedCitation.chunk_id}
                  </div>
                  <h3 className="text-sm font-semibold text-neutral-950 dark:text-white mt-0.5 break-all">
                    {inspectedCitation.source_file}
                  </h3>
                </div>

                {/* Retrieval Score Strip */}
                <div className="grid grid-cols-4 gap-2 text-center bg-neutral-50 dark:bg-[#161616] border border-neutral-200 dark:border-neutral-800 rounded-xl p-2.5 font-mono-code">
                  <div>
                    <div className="text-[10px] text-neutral-500 dark:text-neutral-400">BM25</div>
                    <div className="text-xs font-semibold">
                      {inspectedCitation.bm25_rank ? `#${inspectedCitation.bm25_rank}` : "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-neutral-500 dark:text-neutral-400">Dense</div>
                    <div className="text-xs font-semibold">
                      {inspectedCitation.dense_rank ? `#${inspectedCitation.dense_rank}` : "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-neutral-500 dark:text-neutral-400">RRF</div>
                    <div className="text-xs font-semibold">
                      {inspectedCitation.rrf_score.toFixed(4)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-neutral-500 dark:text-neutral-400">CE Score</div>
                    <div className="text-xs font-semibold">
                      {inspectedCitation.adjusted_score.toFixed(2)}
                    </div>
                  </div>
                </div>

                <div className="bg-neutral-50 dark:bg-[#161616] border border-neutral-200 dark:border-neutral-800 rounded-xl p-3.5 text-xs text-neutral-800 dark:text-neutral-200 leading-relaxed max-h-48 overflow-y-auto">
                  {inspectedCitation.text}
                </div>

                <div className="space-y-1.5 flex-1 flex flex-col">
                  <div className="flex items-center justify-between text-[11px] text-neutral-500 dark:text-neutral-400">
                    <span>Original PDF Page Preview</span>
                    <a
                      href={api.pdfUrl(
                        inspectedCitation.document_id,
                        inspectedCitation.page_number
                      )}
                      target="_blank"
                      rel="noreferrer"
                      className="underline hover:text-black dark:hover:text-white"
                    >
                      Open in new tab
                    </a>
                  </div>
                  <iframe
                    title="PDF Preview"
                    src={api.pdfUrl(
                      inspectedCitation.document_id,
                      inspectedCitation.page_number
                    )}
                    className="w-full h-80 rounded-xl border border-neutral-200 dark:border-neutral-800 bg-neutral-100 dark:bg-neutral-900"
                  />
                </div>
              </div>
            </div>
          ) : (
            /* KNOWLEDGE BASE MODE */
            <div className="flex flex-col h-full min-h-0">
              <div className="lg:hidden h-12 px-5 border-b border-neutral-200 dark:border-neutral-800 flex items-center justify-between shrink-0">
                <h2 className="text-sm font-semibold">Upload Knowledge</h2>
                <button
                  type="button"
                  onClick={() => setRightPanelOpen(false)}
                  title="Collapse panel"
                  className="p-1.5 rounded-lg text-neutral-500 dark:text-neutral-400 hover:text-black dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800 transition cursor-pointer"
                >
                  <PanelRightClose className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="p-5 space-y-4 overflow-y-auto flex-1 min-h-0">
                {/* Dropzone */}
                <div
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    handleFileUpload(e.dataTransfer.files);
                  }}
                  onClick={() => fileInputRef.current?.click()}
                  className="border border-dashed border-neutral-300 dark:border-neutral-700 hover:border-black dark:hover:border-white rounded-2xl p-6 text-center transition cursor-pointer bg-[#FAFAFA] dark:bg-[#161616]"
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,application/pdf"
                    multiple
                    className="hidden"
                    onChange={(e) => handleFileUpload(e.target.files)}
                  />
                  <div className="w-9 h-9 rounded-full bg-white dark:bg-[#0B0B0B] border border-neutral-200 dark:border-neutral-700 mx-auto flex items-center justify-center mb-2.5">
                    <Upload className="w-4 h-4 text-neutral-700 dark:text-neutral-300" />
                  </div>
                  {uploading ? (
                    <div className="space-y-1">
                      <div className="text-xs font-medium text-black dark:text-white">
                        {UPLOAD_STEPS[uploadStepIdx]}
                      </div>
                      <div className="text-[11px] text-neutral-500 dark:text-neutral-400">
                        Adding document to your searchable workspace
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="text-xs font-medium text-neutral-900 dark:text-neutral-100">
                        Click to upload or drag and drop
                      </div>
                      <div className="text-[11px] text-neutral-500 dark:text-neutral-400 mt-1">
                        PDF documents · Ask questions with exact page citations
                      </div>
                    </>
                  )}
                </div>

                {uploadError && (
                  <div className="text-xs bg-neutral-100 dark:bg-neutral-900 border border-neutral-400 dark:border-neutral-700 text-neutral-900 dark:text-neutral-100 rounded-xl px-3.5 py-2">
                    {uploadError}
                  </div>
                )}

                {/* Breadcrumb */}
                <div className="pt-1 text-xs text-neutral-500 dark:text-neutral-400">
                  Workspace <span className="mx-1">›</span>{" "}
                  <span className="font-medium text-neutral-950 dark:text-white">Knowledge Base</span>
                </div>

                <input
                  type="text"
                  value={searchDoc}
                  onChange={(e) => setSearchDoc(e.target.value)}
                  placeholder="Filter documents..."
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-[#161616] text-neutral-950 dark:text-neutral-100 placeholder-neutral-400 dark:placeholder-neutral-500 focus:outline-none focus:border-black dark:focus:border-white"
                />

                {/* Documents List */}
                <div className="border border-neutral-200 dark:border-neutral-800 rounded-xl overflow-hidden">
                  <div className="flex items-center justify-between px-3.5 py-2 bg-neutral-50 dark:bg-[#141414] border-b border-neutral-200 dark:border-neutral-800 text-[10px] font-semibold uppercase tracking-wider text-neutral-500 dark:text-neutral-400">
                    <span>Document</span>
                    <span>Status</span>
                  </div>
                  {filteredDocs.length === 0 ? (
                    <div className="p-6 text-center text-xs text-neutral-400 dark:text-neutral-500">
                      No documents uploaded yet. Drop or click to upload a PDF above to get started.
                    </div>
                  ) : (
                    <div className="divide-y divide-neutral-100 dark:divide-neutral-800/80">
                      {filteredDocs.map((doc) => (
                        <div
                          key={doc.document_id}
                          className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs hover:bg-neutral-50 dark:hover:bg-[#141414] group"
                        >
                          <div className="flex items-start gap-2.5 min-w-0 flex-1">
                            <FileText className="w-3.5 h-3.5 shrink-0 text-neutral-500 dark:text-neutral-400 mt-0.5" />
                            <div className="min-w-0 flex-1">
                              <a
                                href={api.pdfUrl(doc.document_id)}
                                target="_blank"
                                rel="noreferrer"
                                className="block truncate font-medium text-neutral-900 dark:text-neutral-100 hover:underline"
                                title={doc.source_file}
                              >
                                {doc.source_file}
                              </a>
                              <div className="text-[11px] font-mono-code text-neutral-500 dark:text-neutral-400 mt-0.5">
                                {doc.page_count} {doc.page_count === 1 ? "page" : "pages"} · {formatBytes(doc.file_size_bytes)}
                              </div>
                            </div>
                          </div>
                          <div className="shrink-0 flex items-center gap-1.5">
                            <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-medium bg-neutral-900 dark:bg-neutral-100 text-white dark:text-black">
                              Indexed
                            </span>
                            <button
                              type="button"
                              onClick={() => setPendingDeleteDoc(doc)}
                              title="Remove document"
                              className="w-0 opacity-0 overflow-hidden group-hover:w-5 group-hover:opacity-100 p-1 rounded hover:bg-neutral-200 dark:hover:bg-neutral-700 text-neutral-500 dark:text-neutral-400 hover:text-black dark:hover:text-white transition-all cursor-pointer flex items-center justify-center"
                            >
                              <Trash2 className="w-3 h-3 shrink-0" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </section>
      )}
        </div>
      </div>

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        user={user}
        docCount={documents.length}
        queryCount={logs.length}
        isReady={stats.chunks > 0}
        onClearHistory={async () => {
          await api.clearLogs();
          setLogs([]);
        }}
        onLogout={onLogout}
      />

      {/* Delete Confirmation Popup */}
      {pendingDeleteDoc && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[1px] flex items-center justify-center p-4">
          <div className="bg-white dark:bg-[#141414] text-neutral-950 dark:text-neutral-100 border border-neutral-200 dark:border-neutral-800 rounded-2xl w-full max-w-sm p-5 shadow-2xl space-y-4">
            <div className="space-y-1.5">
              <h3 className="text-sm font-semibold text-neutral-950 dark:text-white">Delete document?</h3>
              <p className="text-xs text-neutral-600 dark:text-neutral-400 leading-relaxed">
                Are you sure you want to remove{" "}
                <span className="font-mono-code font-medium text-neutral-950 dark:text-white break-all">
                  {pendingDeleteDoc.source_file}
                </span>
                ? This will remove it from your knowledge base and update the search index.
              </p>
            </div>
            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                type="button"
                disabled={deleting}
                onClick={() => setPendingDeleteDoc(null)}
                className="px-3.5 py-2 text-xs font-medium rounded-lg border border-neutral-300 dark:border-neutral-700 text-neutral-800 dark:text-neutral-200 hover:bg-neutral-100 dark:hover:bg-neutral-800 transition disabled:opacity-50 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={confirmDeleteDocument}
                className="px-3.5 py-2 text-xs font-medium rounded-lg bg-black dark:bg-white text-white dark:text-black hover:bg-neutral-800 dark:hover:bg-neutral-200 transition disabled:opacity-50 cursor-pointer"
              >
                {deleting ? "Deleting..." : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
