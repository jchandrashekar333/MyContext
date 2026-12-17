import { useState } from "react";
import { Check, LogOut, Settings, Trash2, User as UserIcon, X } from "lucide-react";
import type { User } from "../types";

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
  user: User;
  docCount: number;
  queryCount: number;
  isReady: boolean;
  onClearHistory: () => Promise<void>;
  onLogout: () => void;
}

export function SettingsModal({
  open,
  onClose,
  user,
  docCount,
  queryCount,
  isReady,
  onClearHistory,
  onLogout,
}: SettingsModalProps) {
  const [clearing, setClearing] = useState(false);
  const [clearedMsg, setClearedMsg] = useState(false);

  if (!open) return null;

  async function handleClear() {
    setClearing(true);
    setClearedMsg(false);
    try {
      await onClearHistory();
      setClearedMsg(true);
      window.setTimeout(() => setClearedMsg(false), 2000);
    } finally {
      setClearing(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[1px] flex items-center justify-center p-4">
      <div className="bg-white dark:bg-[#141414] text-neutral-950 dark:text-neutral-100 border border-neutral-200 dark:border-neutral-800 rounded-2xl w-full max-w-md shadow-2xl overflow-hidden">
        <div className="px-6 py-4 border-b border-neutral-200 dark:border-neutral-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Settings className="w-4 h-4" />
            <h2 className="text-sm font-semibold">Account & Preferences</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800 hover:text-black dark:hover:text-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 space-y-5">
          {/* Account */}
          <div className="space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400 dark:text-neutral-500">
              Account
            </div>
            <div className="flex items-center justify-between gap-3 p-3.5 rounded-xl border border-neutral-200 dark:border-neutral-800 bg-[#FAFAFA] dark:bg-[#0B0B0B]">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-8 h-8 rounded-full bg-black dark:bg-white text-white dark:text-black flex items-center justify-center shrink-0">
                  <UserIcon className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-neutral-950 dark:text-white truncate">
                    {user.email === "demo@fusionrag.ai" ? "Guest" : user.name}
                  </div>
                  <div className="text-[11px] text-neutral-500 dark:text-neutral-400 truncate">
                    {user.email === "demo@fusionrag.ai" ? "Guest session" : user.email}
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onLogout();
                }}
                className="shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-neutral-300 dark:border-neutral-700 bg-white dark:bg-[#141414] text-xs font-medium text-neutral-800 dark:text-neutral-200 hover:border-black dark:hover:border-white transition cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sign Out
              </button>
            </div>
          </div>

          {/* Workspace & Data */}
          <div className="space-y-2 border-t border-neutral-200 dark:border-neutral-800 pt-4">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400 dark:text-neutral-500">
              Workspace
            </div>
            <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl border border-neutral-200 dark:border-neutral-800 text-xs">
              <div className="flex items-center gap-2">
                <span
                  className={`w-2 h-2 rounded-full ${
                    isReady ? "bg-black dark:bg-white" : "bg-neutral-300 dark:bg-neutral-700"
                  }`}
                />
                <span className="font-medium text-neutral-900 dark:text-neutral-100">
                  {isReady ? "Connected & Ready" : "No Documents Indexed"}
                </span>
              </div>
              <span className="font-mono-code text-[11px] text-neutral-500 dark:text-neutral-400">
                {docCount} PDFs
              </span>
            </div>

            <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl border border-neutral-200 dark:border-neutral-800 text-xs">
              <span className="text-neutral-700 dark:text-neutral-300">Recent query history ({queryCount})</span>
              <button
                type="button"
                disabled={clearing || queryCount === 0}
                onClick={handleClear}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-neutral-300 dark:border-neutral-700 text-[11px] font-medium text-neutral-800 dark:text-neutral-200 hover:border-black dark:hover:border-white transition disabled:opacity-40 cursor-pointer"
              >
                {clearedMsg ? (
                  <>
                    <Check className="w-3 h-3" />
                    Cleared
                  </>
                ) : (
                  <>
                    <Trash2 className="w-3 h-3" />
                    {clearing ? "Clearing..." : "Clear History"}
                  </>
                )}
              </button>
            </div>
          </div>

          <div className="flex justify-end pt-1">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-xs font-medium rounded-lg bg-black dark:bg-white text-white dark:text-black hover:bg-neutral-800 dark:hover:bg-neutral-200 transition cursor-pointer"
            >
              Done
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
