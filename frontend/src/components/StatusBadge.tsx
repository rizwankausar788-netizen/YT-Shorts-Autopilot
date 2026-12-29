import React from "react";

const STYLES: Record<string, string> = {
  connected: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  done: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  completed: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  uploaded: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  ready: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  approved: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  running: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  processing: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  processing_yt: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  uploading: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  queued: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  waiting: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  pending_test: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  pending_oauth: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  timed_out: "bg-orange-500/15 text-orange-300 border-orange-500/30",
  quota_paused: "bg-orange-500/15 text-orange-300 border-orange-500/30",
  stopped: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  disconnected: "bg-slate-600/20 text-slate-400 border-slate-600/30",
  rejected: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  error: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  failed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  blocked_quota: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  demo: "bg-rose-500/20 text-rose-200 border-rose-400/50",
};

const LABELS: Record<string, string> = {
  connected: "Connected",
  disconnected: "Not Connected",
  pending_test: "Test Pending",
  pending_oauth: "Login Pending",
  error: "Error",
  waiting: "Waiting",
  processing: "Processing",
  processing_yt: "YT Processing",
  uploading: "Uploading",
  uploaded: "Uploaded",
  done: "Done",
  completed: "Completed",
  failed: "Failed",
  ready: "Ready",
  approved: "Approved",
  rejected: "Rejected",
  queued: "Queued",
  running: "Running",
  timed_out: "Time Limit (Resume Next)",
  quota_paused: "Quota Paused",
  blocked_quota: "GPU Limit Reached",
  stopped: "Stopped",
  demo: "DEMO",
};

export const StatusBadge: React.FC<{ status: string; label?: string }> = ({ status, label }) => {
  const key = (status || "disconnected").toLowerCase();
  const cls = STYLES[key] || STYLES.disconnected;
  const text = label || LABELS[key] || status;
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border whitespace-nowrap ${cls}`}
    >
      <span
        className={`w-1.5 h-1.5 rounded-full ${
          key === "connected" || key === "done" || key === "completed" || key === "uploaded"
            ? "bg-emerald-400"
            : key === "running" || key === "processing" || key === "processing_yt" || key === "pending_test" || key === "pending_oauth"
            ? "bg-amber-400 animate-pulse"
            : key === "error" || key === "failed" || key === "blocked_quota" || key === "demo"
            ? "bg-rose-400"
            : key === "ready" || key === "approved"
            ? "bg-sky-400"
            : "bg-slate-400"
        }`}
      />
      {text}
    </span>
  );
};
