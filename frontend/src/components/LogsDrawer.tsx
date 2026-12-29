import React, { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, RefreshCw, Terminal, Trash2, X } from "lucide-react";
import { apiFetch, formatIst } from "../lib/api";
import type { AppLogEntry } from "../lib/types";

interface Props {
  open: boolean;
  onClose: () => void;
}

export const LogsDrawer: React.FC<Props> = ({ open, onClose }) => {
  const [logs, setLogs] = useState<AppLogEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const loadLogs = async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ logs: AppLogEntry[] }>("/api/logs?limit=100");
      setLogs(res.logs);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) loadLogs();
  }, [open]);

  if (!open) return null;

  const clearLogs = async () => {
    await apiFetch("/api/logs", { method: "DELETE" });
    setLogs([]);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/70 backdrop-blur-sm p-0 sm:p-4">
      <div className="w-full sm:max-w-2xl max-h-[85vh] flex flex-col rounded-t-3xl sm:rounded-2xl bg-[#0e1526] border border-slate-700/60 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3.5 border-b border-slate-800">
          <div className="flex items-center gap-2">
            <Terminal className="w-5 h-5 text-indigo-400" />
            <div>
              <h3 className="text-sm font-bold text-white">App Activity & Logs</h3>
              <p className="text-[11px] text-slate-400">
                Saari API keys auto-hidden (REDACTED) rehti hain
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={loadLogs}
              className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200"
              title="Refresh logs"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            </button>
            <button
              onClick={clearLogs}
              className="p-2 rounded-xl bg-slate-800 hover:bg-rose-900/50 text-slate-300 hover:text-rose-200"
              title="Clear logs"
            >
              <Trash2 className="w-4 h-4" />
            </button>
            <button
              onClick={onClose}
              className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="overflow-y-auto scrollbar-thin p-3 space-y-2">
          {logs.length === 0 ? (
            <p className="text-center text-sm text-slate-400 py-10">Abhi koi log entry nahi hai.</p>
          ) : (
            logs.map((log) => {
              const expanded = expandedId === log.id;
              return (
                <div
                  key={log.id}
                  className={`rounded-xl border p-3 text-sm ${
                    log.level === "ERROR"
                      ? "bg-rose-950/30 border-rose-500/30"
                      : log.level === "WARNING"
                      ? "bg-amber-950/25 border-amber-500/30"
                      : "bg-slate-900/70 border-slate-800"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                          {log.category}
                        </span>
                        <span className="text-[11px] text-slate-400">{formatIst(log.created_at)}</span>
                      </div>
                      <p className="text-slate-100 leading-snug">{log.message_hinglish}</p>
                    </div>
                    {log.detail_redacted && (
                      <button
                        onClick={() => setExpandedId(expanded ? null : log.id)}
                        className="shrink-0 flex items-center gap-1 text-[11px] text-indigo-300 hover:text-indigo-200 px-2 py-1 rounded-lg bg-slate-800/80"
                      >
                        Tech {expanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                      </button>
                    )}
                  </div>
                  {expanded && log.detail_redacted && (
                    <pre className="mt-2 p-2.5 rounded-lg bg-black/50 text-[11px] text-slate-300 overflow-x-auto whitespace-pre-wrap break-all font-mono">
                      {log.detail_redacted}
                    </pre>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};
