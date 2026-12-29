import React from "react";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Cpu,
  Film,
  ListVideo,
  Play,
  PlugZap,
  Square,
  Terminal,
  UploadCloud,
} from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import type { DashboardData, TabId } from "../lib/types";

interface Props {
  data: DashboardData | null;
  loading: boolean;
  onNavigate: (tab: TabId) => void;
  onRunNow: () => void;
  onStopRun: (runId: number) => void;
  onOpenLogs: () => void;
}

const UPLOAD_MODE_LABELS: Record<string, string> = {
  private_approve: "Private (Approve First)",
  auto_public: "Auto Public",
  auto_unlisted: "Auto Unlisted",
  scheduled: "Scheduled Publish",
};

export const DashboardPage: React.FC<Props> = ({
  data,
  loading,
  onNavigate,
  onRunNow,
  onStopRun,
  onOpenLogs,
}) => {
  if (loading && !data) {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 animate-pulse">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-32 rounded-2xl bg-slate-800/40" />
        ))}
      </div>
    );
  }
  if (!data) return null;

  const { quota, schedule, latest_run, connections } = data;
  const isRunning = latest_run?.status === "running" || latest_run?.status === "queued";
  const allCoreConnected = connections
    .filter((c) => c.provider !== "gemini")
    .every((c) => c.status === "connected");

  const connLabelMap: Record<string, string> = {
    kaggle: "Kaggle GPU",
    google: "YouTube + Drive",
    groq: "Groq AI",
    gemini: "Gemini (Fallback)",
  };

  return (
    <div className="space-y-5">
      {/* Header Quick Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl sm:text-2xl font-extrabold text-white">Channel Dashboard</h2>
          <p className="text-sm text-slate-400">
            Upload Mode:{" "}
            <span className="font-semibold text-indigo-300">
              {UPLOAD_MODE_LABELS[data.upload_mode] || data.upload_mode}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          {isRunning && latest_run ? (
            <button
              onClick={() => onStopRun(latest_run.id)}
              className="flex-1 sm:flex-none px-4 py-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold text-sm flex items-center justify-center gap-2"
            >
              <Square className="w-4 h-4 fill-white" /> Stop Run
            </button>
          ) : (
            <button
              onClick={onRunNow}
              className="flex-1 sm:flex-none px-5 py-3 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-indigo-900/40"
            >
              <Play className="w-4 h-4 fill-white" /> Run Now
            </button>
          )}
          <button
            onClick={onOpenLogs}
            className="px-4 py-3 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-semibold text-sm flex items-center gap-2"
          >
            <Terminal className="w-4 h-4" /> Logs
          </button>
        </div>
      </div>

      {/* Onboarding CTA if core accounts not connected */}
      {!allCoreConnected && (
        <div className="rounded-2xl p-4 sm:p-5 bg-gradient-to-r from-indigo-950/90 to-slate-900 border border-indigo-500/40 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="p-2.5 rounded-xl bg-indigo-500/20 text-indigo-300 shrink-0">
              <PlugZap className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white">Apne Accounts Connect Karein (No Coding!)</h3>
              <p className="text-sm text-slate-300 mt-0.5">
                Live auto-clipping aur YouTube upload ke liye Kaggle, YouTube/Drive, aur Groq key app ke andar se paste karein.
              </p>
            </div>
          </div>
          <button
            onClick={() => onNavigate("connect")}
            className="shrink-0 px-4 py-3 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white font-bold text-sm flex items-center justify-center gap-1.5"
          >
            Setup Wizard Kholein <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <div className="card-glass rounded-2xl p-4">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-400">Aaj ka Run</span>
            <CalendarClock className="w-4 h-4 text-indigo-400" />
          </div>
          <div className="mb-1.5">
            <StatusBadge status={latest_run?.status || "waiting"} label={latest_run ? undefined : "No Run Yet"} />
          </div>
          <p className="text-xs text-slate-400 truncate">
            {latest_run?.is_demo ? "Sample DEMO Run" : `Limit: ${data.settings.max_duration_min} min`}
          </p>
        </div>

        <button
          onClick={() => onNavigate("clips")}
          className="card-glass rounded-2xl p-4 text-left hover:border-sky-500/40 transition"
        >
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-400">Clips Ready</span>
            <Film className="w-4 h-4 text-sky-400" />
          </div>
          <p className="text-2xl sm:text-3xl font-extrabold text-white">{data.clips_ready}</p>
          <p className="text-xs text-slate-400 mt-1">{data.sources_waiting} videos queue me waiting</p>
        </button>

        <button
          onClick={() => onNavigate("history")}
          className="card-glass rounded-2xl p-4 text-left hover:border-emerald-500/40 transition"
        >
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-400">Uploaded Today</span>
            <UploadCloud className="w-4 h-4 text-emerald-400" />
          </div>
          <p className="text-2xl sm:text-3xl font-extrabold text-white">
            {quota.yt_uploads_used}
            <span className="text-sm font-medium text-slate-400"> / {quota.yt_uploads_limit}</span>
          </p>
          <p className="text-xs text-slate-400 mt-1">Total history: {data.uploaded_total} Shorts</p>
        </button>

        <button
          onClick={() => onNavigate("schedule")}
          className="card-glass rounded-2xl p-4 text-left hover:border-amber-500/40 transition"
        >
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-400">Next Run (IST)</span>
            <CalendarClock className="w-4 h-4 text-amber-400" />
          </div>
          <p className="text-base sm:text-lg font-extrabold text-white leading-tight">
            {schedule.next_run_label}
          </p>
          <p className="text-xs text-slate-400 mt-1">
            Max {data.settings.max_shorts_per_day} Shorts/day
          </p>
        </button>
      </div>

      {/* Weekly Kaggle GPU Meter */}
      <div className="card-glass rounded-2xl p-4 sm:p-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <Cpu className="w-5 h-5 text-amber-400" />
            <div>
              <h3 className="text-sm font-bold text-white">Kaggle GPU Budget (Is Hafte)</h3>
              <p className="text-xs text-slate-400">
                Free Kaggle limit ~30 hrs/week (1800 min). Aapka safe budget: {quota.gpu_minutes_limit} min/week.
              </p>
            </div>
          </div>
          <span className="text-sm font-extrabold text-amber-300">
            {quota.gpu_minutes_used.toFixed(0)} / {quota.gpu_minutes_limit} min ({quota.gpu_percent}%)
          </span>
        </div>
        <div className="w-full h-3 rounded-full bg-slate-800 overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              quota.gpu_percent >= 90
                ? "bg-rose-500"
                : quota.gpu_percent >= 75
                ? "bg-amber-400"
                : "bg-gradient-to-r from-emerald-500 to-cyan-400"
            }`}
            style={{ width: `${Math.max(2, quota.gpu_percent)}%` }}
          />
        </div>
        {quota.gpu_warning && (
          <div className="mt-3 flex items-center gap-2 text-xs text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-xl p-2.5">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>Dhyan dein: 80% se zyada weekly GPU budget use ho chuka hai.</span>
          </div>
        )}
      </div>

      {/* Connections Health Grid + Latest Run Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="card-glass rounded-2xl p-4 sm:p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-white">Account Connections</h3>
            <button
              onClick={() => onNavigate("connect")}
              className="text-xs font-semibold text-indigo-400 hover:text-indigo-300"
            >
              Manage →
            </button>
          </div>
          <div className="space-y-2.5">
            {connections.map((c) => (
              <div
                key={c.provider}
                className="flex items-center justify-between p-3 rounded-xl bg-slate-900/70 border border-slate-800"
              >
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-white">{connLabelMap[c.provider] || c.provider}</p>
                  <p className="text-xs text-slate-400 truncate">
                    {c.account_label || c.masked_summary || "Abhi connect nahi hai"}
                  </p>
                </div>
                <StatusBadge status={c.status} />
              </div>
            ))}
          </div>
        </div>

        <div className="card-glass rounded-2xl p-4 sm:p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-bold text-white">Latest Run Summary</h3>
              {latest_run?.is_demo && <StatusBadge status="demo" />}
            </div>
            {latest_run ? (
              <div className="space-y-3">
                <p className="text-sm text-slate-200 leading-relaxed">{latest_run.summary_hinglish}</p>
                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="p-2.5 rounded-xl bg-slate-900/80 border border-slate-800">
                    <p className="text-lg font-extrabold text-white">{latest_run.clips_created}</p>
                    <p className="text-[11px] text-slate-400">Clips Bane</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-900/80 border border-slate-800">
                    <p className="text-lg font-extrabold text-white">{latest_run.gpu_minutes_used.toFixed(0)}m</p>
                    <p className="text-[11px] text-slate-400">GPU Time</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-900/80 border border-slate-800">
                    <p className="text-lg font-extrabold text-white">{latest_run.clips_skipped_resume}</p>
                    <p className="text-[11px] text-slate-400">Skipped</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="py-6 text-center text-slate-400 text-sm">
                <CheckCircle2 className="w-8 h-8 mx-auto mb-2 opacity-40" />
                Abhi koi run nahi chala hai. Source Queue me video add karke Run Now dabayein.
              </div>
            )}
          </div>

          <button
            onClick={() => onNavigate("queue")}
            className="mt-4 w-full py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-sm font-semibold flex items-center justify-center gap-2"
          >
            <ListVideo className="w-4 h-4" /> Source Queue Kholein
          </button>
        </div>
      </div>
    </div>
  );
};
