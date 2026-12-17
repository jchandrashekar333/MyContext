import { useState } from "react";
import { ArrowRight, ArrowUp, ChevronDown, Zap } from "lucide-react";
import { api, setStoredToken } from "../api";
import { Mascot } from "./Mascot";
import type { User } from "../types";

interface LoginPageProps {
  onSuccess: (user: User) => void;
}

const HOW_IT_WORKS = [
  {
    step: "01",
    title: "Upload PDFs",
    desc: "Drop in research papers, manuals, or reports. Every page is cleaned and indexed automatically.",
  },
  {
    step: "02",
    title: "Hybrid Search",
    desc: "Combines exact keyword matching and dense semantic search, then reranks top passages.",
  },
  {
    step: "03",
    title: "Cited Answers",
    desc: "Read verified answers with clickable page chips that open the exact PDF page inline.",
  },
];

const FAQS = [
  {
    q: "What happens if my PDFs don't contain the answer?",
    a: "MyContext refuses to guess and tells you there is insufficient evidence in your uploaded documents.",
  },
  {
    q: "How accurate are the page citations?",
    a: "Every citation chip comes directly from the reranked PDF page and opens the exact source page for inspection.",
  },
  {
    q: "What kind of PDFs work best?",
    a: "Any text-based PDF — technical papers, engineering manuals, project reports, resumes, or lecture notes.",
  },
  {
    q: "Can I upload new PDFs anytime?",
    a: "Yes — drag and drop new PDFs into the Knowledge Base and start asking questions right away.",
  },
];

export function LoginPage({ onSuccess }: LoginPageProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const [inputsUnlocked, setInputsUnlocked] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "login"
          ? await api.login(email, password)
          : await api.register(email, name, password);
      setStoredToken(res.access_token);
      onSuccess(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleDemo() {
    setError(null);
    setLoading(true);
    try {
      const res = await api.demoLogin();
      setStoredToken(res.access_token);
      onSuccess(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      setLoading(false);
    }
  }

  function scrollToSection(id: string) {
    if (id === "home") {
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  }

  return (
    <div id="home" className="min-h-screen bg-[#0B0B0B] text-white flex flex-col">
      {/* Option 1: Sticky Floating Center Pill Navbar */}
      <header className="sticky top-0 z-40 px-6 sm:px-8 py-4 flex items-center justify-between bg-[#0B0B0B]/85 backdrop-blur-md">
        <button
          type="button"
          onClick={() => scrollToSection("home")}
          className="flex items-center gap-2.5 cursor-pointer"
        >
          <Mascot
            alt="MyContext mascot"
            className="w-8 h-8 drop-shadow-sm"
          />
          <span className="text-base font-semibold tracking-tight">MyContext</span>
        </button>

        {/* Center Floating Pill */}
        <nav
          aria-label="Primary"
          className="hidden md:flex items-center gap-1 px-2 py-1.5 rounded-full bg-[#141414]/95 border border-neutral-800 shadow-lg"
        >
          {[
            { label: "Home", id: "home" },
            { label: "How it works", id: "how-it-works" },
            { label: "FAQ", id: "faq" },
          ].map((nav) => (
            <button
              key={nav.id}
              type="button"
              onClick={() => scrollToSection(nav.id)}
              className="px-3.5 py-1.5 rounded-full text-xs text-neutral-300 hover:text-white hover:bg-neutral-800/80 transition cursor-pointer"
            >
              {nav.label}
            </button>
          ))}
          <button
            type="button"
            onClick={handleDemo}
            disabled={loading}
            className="ml-1 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-white text-black text-xs font-medium hover:bg-neutral-200 transition disabled:opacity-50 cursor-pointer"
          >
            Try Guest
            <ArrowRight className="w-3 h-3" />
          </button>
        </nav>

        {/* Right spacer / Mobile quick CTA */}
        <div className="md:w-[116px] flex justify-end">
          <button
            type="button"
            onClick={handleDemo}
            disabled={loading}
            className="md:hidden inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-white text-black text-xs font-medium cursor-pointer"
          >
            Try Guest
            <ArrowRight className="w-3 h-3" />
          </button>
        </div>
      </header>

      {/* Main Split Container (Hero kept clean as-is) */}
      <main className="min-h-[calc(100vh-76px)] max-w-6xl w-full mx-auto px-6 py-6 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
        {/* Left: Editorial Copy & Auth Card */}
        <section className="lg:col-span-6 space-y-6">
          <div className="space-y-3">
            <h1 className="font-serif-display text-5xl sm:text-6xl tracking-tight leading-[1.05] text-white">
              Question your
              <br />
              technical docs.
            </h1>
            <p className="text-neutral-400 text-base max-w-md leading-relaxed">
              Ask questions across your PDFs and get verified, evidence-grounded answers
              cited down to the exact page.
            </p>
          </div>

          <div className="bg-[#141414] border border-neutral-800 rounded-2xl p-6 max-w-md shadow-2xl space-y-4">
            <button
              type="button"
              onClick={handleDemo}
              disabled={loading}
              className="w-full py-2.5 px-4 rounded-xl bg-white text-black font-medium text-sm flex items-center justify-center gap-2 hover:bg-neutral-200 transition disabled:opacity-50 cursor-pointer"
            >
              <Zap className="w-4 h-4" />
              Continue as Guest
            </button>

            <div className="flex items-center gap-3 text-[11px] uppercase tracking-widest text-neutral-500">
              <div className="h-px flex-1 bg-neutral-800" />
              <span>or</span>
              <div className="h-px flex-1 bg-neutral-800" />
            </div>

            <form onSubmit={handleSubmit} autoComplete="off" className="space-y-3">
              {mode === "register" && (
                <input
                  type="text"
                  name="fusionrag_full_name"
                  autoComplete="off"
                  readOnly={!inputsUnlocked}
                  onPointerDown={() => setInputsUnlocked(true)}
                  onFocus={() => setInputsUnlocked(true)}
                  required
                  placeholder="Full name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="dark-input w-full px-3.5 py-2.5 rounded-xl bg-[#0B0B0B] border border-neutral-800 text-sm text-white placeholder-neutral-500 focus:outline-none focus:border-white transition cursor-text"
                />
              )}
              <input
                type="email"
                name="fusionrag_login_id"
                autoComplete="off"
                readOnly={!inputsUnlocked}
                onPointerDown={() => setInputsUnlocked(true)}
                onFocus={() => setInputsUnlocked(true)}
                required
                placeholder="Enter your email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="dark-input w-full px-3.5 py-2.5 rounded-xl bg-[#0B0B0B] border border-neutral-800 text-sm text-white placeholder-neutral-500 focus:outline-none focus:border-white transition cursor-text"
              />
              <input
                type="password"
                name="fusionrag_login_key"
                autoComplete="new-password"
                readOnly={!inputsUnlocked}
                onPointerDown={() => setInputsUnlocked(true)}
                onFocus={() => setInputsUnlocked(true)}
                required
                minLength={6}
                placeholder="Enter password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="dark-input w-full px-3.5 py-2.5 rounded-xl bg-[#0B0B0B] border border-neutral-800 text-sm text-white placeholder-neutral-500 focus:outline-none focus:border-white transition cursor-text"
              />

              {error && (
                <div className="text-xs text-neutral-200 bg-neutral-900 border border-neutral-700 rounded-lg px-3 py-2">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-xl bg-neutral-900 border border-neutral-700 text-white font-medium text-sm flex items-center justify-center gap-2 hover:bg-neutral-800 transition disabled:opacity-50 cursor-pointer"
              >
                {loading
                  ? "Signing in..."
                  : mode === "login"
                  ? "Continue with email"
                  : "Create researcher account"}
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>

            <div className="pt-1 text-center">
              <button
                type="button"
                onClick={() => {
                  setMode(mode === "login" ? "register" : "login");
                  setError(null);
                }}
                className="text-xs text-neutral-400 hover:text-white transition cursor-pointer"
              >
                {mode === "login"
                  ? "Need an account? Create one"
                  : "Already have an account? Sign in"}
              </button>
            </div>
          </div>
        </section>

        {/* Right: Big Mascot Hero (Option 2) */}
        <section className="lg:col-span-6 flex items-center justify-center">
          <div className="relative flex items-center justify-center w-full max-w-md py-6">
            <div
              aria-hidden="true"
              className="absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(255,255,255,0.08),transparent_65%)] pointer-events-none"
            />
            <Mascot
              alt="MyContext Mascot"
              className="relative w-72 h-72 sm:w-80 sm:h-80 lg:w-[390px] lg:h-[390px] drop-shadow-[0_24px_48px_rgba(0,0,0,0.85)]"
            />
          </div>
        </section>
      </main>

      {/* Plain Below-the-Fold Sections */}
      <div className="max-w-6xl w-full mx-auto px-6 pb-20 space-y-20 border-t border-neutral-900 pt-16">
        {/* 1. How It Works */}
        <section id="how-it-works" className="scroll-mt-24 space-y-6">
          <div className="space-y-1.5">
            <p className="text-xs font-mono-code uppercase tracking-widest text-neutral-500">
              How It Works
            </p>
            <h2 className="text-2xl font-semibold tracking-tight text-white">
              From raw PDFs to verified page citations
            </h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {HOW_IT_WORKS.map((item) => (
              <div
                key={item.step}
                className="bg-[#141414] border border-neutral-800 rounded-2xl p-6 space-y-2.5"
              >
                <span className="text-xs font-mono-code text-neutral-500">{item.step}</span>
                <h3 className="text-base font-semibold text-white">{item.title}</h3>
                <p className="text-sm text-neutral-400 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* 2. FAQ */}
        <section id="faq" className="scroll-mt-24 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          <div className="lg:col-span-4 space-y-1.5">
            <p className="text-xs font-mono-code uppercase tracking-widest text-neutral-500">
              FAQ
            </p>
            <h2 className="text-2xl font-semibold tracking-tight text-white">
              Common questions
            </h2>
            <p className="text-sm text-neutral-400">
              Straight answers on how MyContext handles your files and citations.
            </p>
          </div>

          <div className="lg:col-span-8 space-y-2.5">
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div
                  key={item.q}
                  className="bg-[#141414] border border-neutral-800 rounded-xl overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full px-5 py-4 flex items-center justify-between text-left gap-4 cursor-pointer hover:bg-neutral-900/60 transition"
                  >
                    <span className="text-sm font-medium text-white">{item.q}</span>
                    <ChevronDown
                      className={`w-4 h-4 text-neutral-400 shrink-0 transition-transform ${
                        isOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>
                  {isOpen && (
                    <div className="px-5 pb-4 text-sm text-neutral-400 leading-relaxed border-t border-neutral-800/60 pt-3">
                      {item.a}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      </div>

      {/* Minimal Footer + Oversized Watermark Wordmark */}
      <footer className="border-t border-neutral-900 pt-8 overflow-hidden">
        <div className="max-w-6xl mx-auto px-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-neutral-500">
          <span>MyContext · Grounded Document Assistant</span>
          <button
            type="button"
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
            className="inline-flex items-center gap-1.5 text-neutral-300 hover:text-white transition cursor-pointer"
          >
            Back to sign in
            <ArrowUp className="w-3.5 h-3.5" />
          </button>
        </div>

        <div
          aria-hidden="true"
          className="mt-10 pb-8 px-4 sm:px-8 w-full flex items-end justify-center select-none pointer-events-none"
        >
          <img
            src="/mascot-stand.png"
            alt=""
            draggable={false}
            className="w-[clamp(3.6rem,13vw,13rem)] h-auto -mr-[0.45vw] shrink-0 drop-shadow-[0_14px_28px_rgba(0,0,0,0.65)]"
          />
          <span className="block text-[clamp(3.8rem,15.2vw,15.2rem)] font-bold tracking-[-0.04em] leading-[0.76] text-white/[0.09]">
            MyContext
          </span>
        </div>
      </footer>
    </div>
  );
}
