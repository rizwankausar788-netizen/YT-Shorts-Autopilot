import React, { useEffect, useState } from "react";
import { Lock, Save, Sparkles, Trash2 } from "lucide-react";
import { apiFetch } from "../lib/api";
import type { AppSettingsData } from "../lib/types";

interface Props {
  onToast: (kind: "success" | "error", text: string) => void;
  onRefreshDashboard: () => void;
}

const UPLOAD_MODES = [
  {
    id: "private_approve",
    title: "Private (Approve First) — Safe Default",
    desc: "Har ready clip pehle Ready Clips me aayega. Aap preview dekhkar Approve dabayenge tabhi upload hoga.",
  },
  {
    id: "auto_public",
    title: "Auto Public",
    desc: "Clip ready hote hi bina wait kiye seedha YouTube par Public upload ho jaayega.",
  },
  {
    id: "auto_unlisted",
    title: "Auto Unlisted",
    desc: "Upload automatic hoga lekin Unlisted link ke roop me — sirf link wale log dekh payenge.",
  },
  {
    id: "scheduled",
    title: "Scheduled Publish",
    desc: "Private upload karke aapke chosen IST time par YouTube automatically Public karega.",
  },
];

export const SettingsPage: React.FC<Props> = ({ onToast, onRefreshDashboard }) => {
  const [settings, setSettings] = useState<AppSettingsData | null>(null);
  const [saving, setSaving] = useState(false);
  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");

  const load = async () => {
    const res = await apiFetch<{ settings: AppSettingsData }>("/api/settings");
    setSettings(res.settings);
  };

  useEffect(() => {
    load();
  }, []);

  if (!settings) return <div className="p-6 text-slate-400 text-sm">Loading settings...</div>;

  const saveSettings = async () => {
    setSaving(true);
    try {
      const res = await apiFetch<{ settings: AppSettingsData; message: string }>("/api/settings", {
        method: "PATCH",
        body: JSON.stringify({
          upload_mode: settings.upload_mode,
          scheduled_publish_time_ist: settings.scheduled_publish_time_ist,
          default_ai_disclosure: settings.default_ai_disclosure,
          default_made_for_kids: settings.default_made_for_kids,
          ai_provider_order: settings.ai_provider_order,
        }),
      });
      setSettings(res.settings);
      onToast("success", res.message);
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setSaving(false);
    }
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiFetch<{ message: string }>("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      });
      setCurPw("");
      setNewPw("");
      onToast("success", res.message);
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  const seedDemo = async () => {
    const res = await apiFetch<{ message: string }>("/api/demo/seed", { method: "POST" });
    onToast("success", res.message);
    await load();
    onRefreshDashboard();
  };

  const resetDemo = async () => {
    const res = await apiFetch<{ message: string }>("/api/demo/reset", { method: "POST" });
    onToast("success", res.message);
    await load();
    onRefreshDashboard();
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl sm:text-2xl font-extrabold text-white">Settings</h2>
        <p className="text-sm text-slate-400">Upload Mode, YouTube compliance flags, AI priority aur password control.</p>
      </div>

      {/* Upload Mode Selector */}
      <div className="card-glass rounded-2xl p-4 sm:p-5 space-y-4">
        <h3 className="text-base font-bold text-white">Upload Mode (Auto ya Approve First?)</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {UPLOAD_MODES.map((m) => {
            const active = settings.upload_mode === m.id;
            return (
              <button
                type="button"
                key={m.id}
                onClick={() => setSettings({ ...settings, upload_mode: m.id as any })}
                className={`text-left p-4 rounded-2xl border transition ${
                  active
                    ? "bg-indigo-600/20 border-indigo-400 text-white"
                    : "bg-slate-900/70 border-slate-800 text-slate-300 hover:border-slate-600"
                }`}
              >
                <p className="text-sm font-bold">{m.title}</p>
                <p className="text-xs text-slate-400 mt-1 leading-relaxed">{m.desc}</p>
              </button>
            );
          })}
        </div>

        {settings.upload_mode === "scheduled" && (
          <div className="max-w-xs">
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">
              Publish Time (Asia/Kolkata IST)
            </label>
            <input
              type="time"
              value={settings.scheduled_publish_time_ist}
              onChange={(e) => setSettings({ ...settings, scheduled_publish_time_ist: e.target.value })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
            />
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
          <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={settings.default_ai_disclosure}
              onChange={(e) => setSettings({ ...settings, default_ai_disclosure: e.target.checked })}
              className="mt-0.5 accent-indigo-500"
            />
            <span>
              <strong>Default AI-Content Disclosure:</strong> Realistic altered/AI content ho to YouTube ko batayein.
            </span>
          </label>
          <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={settings.default_made_for_kids}
              onChange={(e) => setSettings({ ...settings, default_made_for_kids: e.target.checked })}
              className="mt-0.5 accent-indigo-500"
            />
            <span>
              <strong>Default Made for Kids:</strong> Sirf bacchon ke content ke liye tick karein.
            </span>
          </label>
        </div>

        <div className="max-w-md">
          <label className="block text-xs font-semibold text-slate-300 mb-1.5">AI Provider Priority</label>
          <select
            value={settings.ai_provider_order}
            onChange={(e) => setSettings({ ...settings, ai_provider_order: e.target.value })}
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-white text-sm"
          >
            <option value="groq,gemini,local">Groq → Gemini → Local Fallback (Recommended)</option>
            <option value="gemini,groq,local">Gemini → Groq → Local Fallback</option>
            <option value="local">Sirf Local Scoring (No AI key)</option>
          </select>
        </div>

        <button
          disabled={saving}
          onClick={saveSettings}
          className="px-6 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-sm flex items-center gap-2"
        >
          <Save className="w-4 h-4" /> {saving ? "Saving..." : "Save Settings"}
        </button>
      </div>

      {/* Demo Mode Controls */}
      <div className="card-glass rounded-2xl p-4 sm:p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Sparkles className="w-5 h-5 text-rose-400" />
          <h3 className="text-base font-bold text-white">Demo Mode Controls</h3>
        </div>
        <p className="text-xs text-slate-400">
          Demo items par hamesha <strong>DEMO</strong> badge hota hai aur wo kabhi Kaggle ya YouTube par upload nahi hote.
        </p>
        <div className="flex flex-wrap gap-2.5">
          <button
            onClick={seedDemo}
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-bold"
          >
            Load Sample DEMO Data
          </button>
          <button
            onClick={resetDemo}
            className="px-4 py-2.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-sm font-bold flex items-center gap-1.5"
          >
            <Trash2 className="w-4 h-4" /> Clear DEMO Data
          </button>
        </div>
      </div>

      {/* Change Admin Password */}
      <form onSubmit={changePassword} className="card-glass rounded-2xl p-4 sm:p-5 space-y-3 max-w-lg">
        <div className="flex items-center gap-2">
          <Lock className="w-5 h-5 text-slate-300" />
          <h3 className="text-base font-bold text-white">Change Admin Password</h3>
        </div>
        <input
          type="password"
          required
          value={curPw}
          onChange={(e) => setCurPw(e.target.value)}
          placeholder="Current Password"
          className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
        />
        <input
          type="password"
          required
          minLength={6}
          value={newPw}
          onChange={(e) => setNewPw(e.target.value)}
          placeholder="New Password (min 6 chars)"
          className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
        />
        <button
          type="submit"
          className="px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-600 text-white text-sm font-bold"
        >
          Update Password
        </button>
      </form>
    </div>
  );
};
