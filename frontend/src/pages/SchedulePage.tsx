import React, { useEffect, useState } from "react";
import { AlertTriangle, CalendarClock, Cpu, Play, RefreshCw, Save, Square } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { apiFetch, formatIst } from "../lib/api";
import type { AppSettingsData, PipelineRun, QuotaSnapshot, ScheduleInfo } from "../lib/types";

interface Props {
  onToast: (kind: "success" | "error", text: string) => void;
  onRefreshDashboard: () => void;
}

export const SchedulePage: React.FC<Props> = ({ onToast, onRefreshDashboard }) => {
  const [settings, setSettings] = useState<AppSettingsData | null>(null);
  const [schedule, setSchedule] = useState<ScheduleInfo | null>(null);
  const [quota, setQuota] = useState<QuotaSnapshot | null>(null);
  const [runs, setRuns] = useState<PipelineRun[]>([]);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    try {
      const [sRes, rRes] = await Promise.all([
        apiFetch<{ settings: AppSettingsData; schedule: ScheduleInfo }>("/api/settings"),
        apiFetch<{ runs: PipelineRun[]; quota: QuotaSnapshot }>("/api/runs"),
      ]);
      setSettings(sRes.settings);
      setSchedule(sRes.schedule);
      setRuns(rRes.runs);
      setQuota(rRes.quota);
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (!settings) return <div className="p-6 text-slate-400 text-sm">Loading schedule...</div>;

  const save = async () => {
    setSaving(true);
    try {
      const res = await apiFetch<{ settings: AppSettingsData; schedule: ScheduleInfo; message: string }>(
        "/api/settings",
        {
          method: "PATCH",
          body: JSON.stringify({
            daily_run_enabled: settings.daily_run_enabled,
            daily_run_time_ist: settings.daily_run_time_ist,
            max_duration_min: settings.max_duration_min,
            max_shorts_per_day: settings.max_shorts_per_day,
            weekly_gpu_budget_min: settings.weekly_gpu_budget_min,
            caption_style: settings.caption_style,
            clip_min_sec: settings.clip_min_sec,
            clip_max_sec: settings.clip_max_sec,
            language: settings.language,
          }),
        }
      );
      setSettings(res.settings);
      setSchedule(res.schedule);
      onToast("success", res.message);
      onRefreshDashboard();
      await load();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setSaving(false);
    }
  };

  const startNow = async () => {
    try {
      const res = await apiFetch<{ ok: boolean; message: string }>("/api/runs/start", { method: "POST" });
      onToast(res.ok ? "success" : "error", res.message);
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  const stopRun = async (id: number) => {
    try {
      const res = await apiFetch<{ ok: boolean; message: string }>(`/api/runs/${id}/stop`, { method: "POST" });
      onToast(res.ok ? "success" : "error", res.message);
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  const syncRun = async (id: number) => {
    try {
      const res = await apiFetch<{ ok: boolean; message?: string }>(`/api/runs/${id}/sync`, { method: "POST" });
      onToast(res.ok ? "success" : "error", res.message || "Status refreshed.");
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  const activeRun = runs.find((r) => r.status === "running" || r.status === "queued");

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl sm:text-2xl font-extrabold text-white">Daily Run / Schedule</h2>
          <p className="text-sm text-slate-400">
            Next Run: <strong className="text-amber-300">{schedule?.next_run_label || "—"}</strong>
          </p>
        </div>
        {activeRun ? (
          <button
            onClick={() => stopRun(activeRun.id)}
            className="px-5 py-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold text-sm flex items-center justify-center gap-2"
          >
            <Square className="w-4 h-4 fill-white" /> Stop Active Run
          </button>
        ) : (
          <button
            onClick={startNow}
            className="px-5 py-3 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white font-bold text-sm flex items-center justify-center gap-2"
          >
            <Play className="w-4 h-4 fill-white" /> Run Now
          </button>
        )}
      </div>

      {/* Quota Meter */}
      {quota && (
        <div className="card-glass rounded-2xl p-4 space-y-2">
          <div className="flex items-center justify-between gap-2 text-sm">
            <span className="font-bold text-white flex items-center gap-2">
              <Cpu className="w-4 h-4 text-amber-400" /> Weekly GPU Quota Guard
            </span>
            <span className="font-bold text-amber-300">
              {quota.gpu_minutes_used.toFixed(0)} / {quota.gpu_minutes_limit} min
            </span>
          </div>
          <div className="w-full h-3 rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-amber-400"
              style={{ width: `${Math.max(2, quota.gpu_percent)}%` }}
            />
          </div>
          <p className="text-xs text-slate-400">
            2 hours/day = 14 hrs/week (840 min), jo Kaggle ke ~30 hrs/week free GPU limit ke safely andar hai.
            Agar budget exceed hone lage to app run ko pause/block kar dega.
          </p>
          {quota.gpu_warning && (
            <div className="flex items-center gap-2 text-xs text-amber-200 bg-amber-500/10 border border-amber-500/30 p-2 rounded-lg">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              80%+ weekly GPU budget use ho chuka hai!
            </div>
          )}
        </div>
      )}

      {/* Settings Form */}
      <div className="card-glass rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center gap-2.5">
            <CalendarClock className="w-5 h-5 text-indigo-400" />
            <div>
              <p className="text-sm font-bold text-white">Daily Auto Run (Phone band ho tab bhi chalega)</p>
              <p className="text-xs text-slate-400">Backend scheduler server par roz set time par Kaggle run start karega.</p>
            </div>
          </div>
          <input
            type="checkbox"
            checked={settings.daily_run_enabled}
            onChange={(e) => setSettings({ ...settings, daily_run_enabled: e.target.checked })}
            className="w-5 h-5 accent-indigo-500"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Start Time (Asia/Kolkata IST)</label>
            <input
              type="time"
              value={settings.daily_run_time_ist}
              onChange={(e) => setSettings({ ...settings, daily_run_time_ist: e.target.value })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Max Run Duration (Hard Timeout)</label>
            <div className="grid grid-cols-2 gap-2">
              {[60, 120].map((m) => (
                <button
                  type="button"
                  key={m}
                  onClick={() => setSettings({ ...settings, max_duration_min: m })}
                  className={`py-2.5 rounded-xl text-sm font-bold border ${
                    settings.max_duration_min === m
                      ? "bg-indigo-600 border-indigo-400 text-white"
                      : "bg-slate-900 border-slate-700 text-slate-300"
                  }`}
                >
                  {m === 60 ? "1 Hour" : "2 Hours"}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Max Shorts Per Day</label>
            <input
              type="number"
              min={1}
              max={20}
              value={settings.max_shorts_per_day}
              onChange={(e) => setSettings({ ...settings, max_shorts_per_day: Number(e.target.value) })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Weekly GPU Budget (Minutes)</label>
            <input
              type="number"
              min={60}
              max={1800}
              step={30}
              value={settings.weekly_gpu_budget_min}
              onChange={(e) => setSettings({ ...settings, weekly_gpu_budget_min: Number(e.target.value) })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Caption Style</label>
            <select
              value={settings.caption_style}
              onChange={(e) => setSettings({ ...settings, caption_style: e.target.value as any })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
            >
              <option value="bold_yellow">Bold Yellow (Viral)</option>
              <option value="clean_white">Clean White (Minimal)</option>
              <option value="neon_pop">Neon Pop (Gaming/Tech)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Output Language</label>
            <select
              value={settings.language}
              onChange={(e) => setSettings({ ...settings, language: e.target.value as any })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
            >
              <option value="hinglish">Hinglish (Default)</option>
              <option value="hindi">Hindi</option>
              <option value="english">English</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Min Clip Length (sec)</label>
            <input
              type="number"
              min={10}
              max={50}
              value={settings.clip_min_sec}
              onChange={(e) => setSettings({ ...settings, clip_min_sec: Number(e.target.value) })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Max Clip Length (sec)</label>
            <input
              type="number"
              min={15}
              max={60}
              value={settings.clip_max_sec}
              onChange={(e) => setSettings({ ...settings, clip_max_sec: Number(e.target.value) })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
            />
          </div>
        </div>

        <button
          disabled={saving}
          onClick={save}
          className="px-6 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-sm flex items-center gap-2"
        >
          <Save className="w-4 h-4" /> {saving ? "Saving..." : "Schedule Settings Save Karein"}
        </button>
      </div>

      {/* Run History */}
      <div className="space-y-2.5">
        <h3 className="text-sm font-bold text-slate-300">Recent Runs & Checkpoints</h3>
        {runs.length === 0 ? (
          <div className="card-glass rounded-2xl p-6 text-center text-sm text-slate-400">
            Abhi koi run record nahi hai.
          </div>
        ) : (
          runs.map((r) => (
            <div key={r.id} className="card-glass rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="space-y-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  {r.is_demo && <StatusBadge status="demo" />}
                  <StatusBadge status={r.status} />
                  <span className="text-xs text-slate-400 uppercase">{r.trigger_type}</span>
                  <span className="text-xs text-slate-400">{formatIst(r.started_at)}</span>
                </div>
                <p className="text-sm text-slate-200">{r.summary_hinglish}</p>
                <p className="text-xs text-slate-400">
                  GPU: {r.gpu_minutes_used.toFixed(1)} min / {r.duration_limit_min}m limit • Clips: {r.clips_created} • Resume Skipped: {r.clips_skipped_resume}
                </p>
              </div>
              {r.status === "running" && (
                <button
                  onClick={() => syncRun(r.id)}
                  className="shrink-0 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold flex items-center gap-1.5"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> Sync Status
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
