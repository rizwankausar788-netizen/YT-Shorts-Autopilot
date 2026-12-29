import React, { useEffect, useState } from "react";
import { FolderOpen, Link2, RotateCcw, ShieldAlert, Trash2, UploadCloud } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { apiFetch, formatIst } from "../lib/api";
import type { SourceItem } from "../lib/types";

interface Props {
  onToast: (kind: "success" | "error", text: string) => void;
  onRefreshDashboard: () => void;
}

export const QueuePage: React.FC<Props> = ({ onToast, onRefreshDashboard }) => {
  const [sources, setSources] = useState<SourceItem[]>([]);
  const [mode, setMode] = useState<"url" | "drive" | "upload">("url");
  const [urlsText, setUrlsText] = useState("");
  const [title, setTitle] = useState("");
  const [rightsConfirmed, setRightsConfirmed] = useState(false);
  const [driveFiles, setDriveFiles] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    try {
      const res = await apiFetch<{ sources: SourceItem[] }>("/api/sources");
      setSources(res.sources);
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const addUrls = async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ message: string }>("/api/sources/urls", {
        method: "POST",
        body: JSON.stringify({ urls_text: urlsText, title, rights_confirmed: rightsConfirmed }),
      });
      setUrlsText("");
      setTitle("");
      onToast("success", res.message);
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setLoading(false);
    }
  };

  const loadDriveFiles = async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ files: any[] }>("/api/sources/drive-files");
      setDriveFiles(res.files);
      if (!res.files.length) onToast("success", "Drive Input folder khaali hai. Usme koi video upload karein.");
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setLoading(false);
    }
  };

  const addDriveFile = async (f: any) => {
    try {
      await apiFetch("/api/sources/drive", {
        method: "POST",
        body: JSON.stringify({ file_id: f.id, title: f.name, rights_confirmed: rightsConfirmed }),
      });
      onToast("success", `'${f.name}' queue me add ho gayi!`);
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  const uploadFile = async (file: File) => {
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("rights_confirmed", rightsConfirmed ? "true" : "false");
      await apiFetch("/api/sources/upload", { method: "POST", body: fd });
      onToast("success", `'${file.name}' upload & queue ho gayi!`);
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setLoading(false);
    }
  };

  const retryItem = async (id: number) => {
    await apiFetch(`/api/sources/${id}/retry`, { method: "POST" });
    onToast("success", "Video retry ke liye waiting me daal di gayi.");
    await load();
  };

  const removeItem = async (id: number) => {
    await apiFetch(`/api/sources/${id}`, { method: "DELETE" });
    onToast("success", "Video queue se hata di gayi.");
    await load();
    onRefreshDashboard();
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl sm:text-2xl font-extrabold text-white">Source Queue</h2>
        <p className="text-sm text-slate-400">
          Long videos add karein — duplicate detection automatic hai, ek video do baar process nahi hogi.
        </p>
      </div>

      {/* Add Source Card */}
      <div className="card-glass rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="grid grid-cols-3 gap-2">
          {[
            { id: "url", label: "YouTube URL", icon: Link2 },
            { id: "drive", label: "Google Drive", icon: FolderOpen },
            { id: "upload", label: "Upload File", icon: UploadCloud },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setMode(id as any)}
              className={`py-2.5 px-2 rounded-xl text-xs sm:text-sm font-bold flex items-center justify-center gap-1.5 border transition ${
                mode === id
                  ? "bg-indigo-600 border-indigo-400 text-white"
                  : "bg-slate-900/70 border-slate-800 text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="truncate">{label}</span>
            </button>
          ))}
        </div>

        {/* Rights Reminder */}
        <label className="flex items-start gap-2.5 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-100 cursor-pointer">
          <input
            type="checkbox"
            checked={rightsConfirmed}
            onChange={(e) => setRightsConfirmed(e.target.checked)}
            className="mt-0.5 w-4 h-4 accent-amber-400 shrink-0"
          />
          <span className="flex items-start gap-1.5">
            <ShieldAlert className="w-4 h-4 text-amber-300 shrink-0" />
            <span>
              <strong>Rights Reminder:</strong> Main confirm karta hoon ki sirf wahi videos add kar raha hoon jinka clip/re-upload karne ka right mere paas hai.
            </span>
          </span>
        </label>

        {mode === "url" && (
          <div className="space-y-3">
            <textarea
              rows={3}
              value={urlsText}
              onChange={(e) => setUrlsText(e.target.value)}
              placeholder={"https://www.youtube.com/watch?v=...\nEk line me ek URL (multiple URLs allowed)"}
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
            />
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Optional Video Title (single URL ke liye)"
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
            />
            <button
              disabled={loading || !urlsText.trim()}
              onClick={addUrls}
              className="w-full sm:w-auto px-6 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-bold text-sm"
            >
              Queue Me Add Karein
            </button>
          </div>
        )}

        {mode === "drive" && (
          <div className="space-y-3">
            <button
              disabled={loading}
              onClick={loadDriveFiles}
              className="px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-600 text-white text-sm font-semibold"
            >
              Google Drive Input Folder Load Karein
            </button>
            {driveFiles.length > 0 && (
              <div className="space-y-2">
                {driveFiles.map((f) => (
                  <div
                    key={f.id}
                    className="flex items-center justify-between gap-2 p-3 rounded-xl bg-slate-900 border border-slate-800"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-white truncate">{f.name}</p>
                      <p className="text-xs text-slate-400">
                        {f.size ? `${(Number(f.size) / (1024 * 1024)).toFixed(1)} MB` : "Video"}
                      </p>
                    </div>
                    <button
                      onClick={() => addDriveFile(f)}
                      className="shrink-0 px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold"
                    >
                      + Add
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {mode === "upload" && (
          <label className="flex flex-col items-center justify-center p-6 border-2 border-dashed border-slate-700 hover:border-indigo-500 rounded-2xl cursor-pointer bg-slate-900/50 text-center">
            <UploadCloud className="w-8 h-8 text-indigo-400 mb-2" />
            <span className="text-sm font-bold text-white">Video file chunein (.mp4, .mov, .mkv)</span>
            <span className="text-xs text-slate-400 mt-1">
              {rightsConfirmed ? "Click karke upload start karein" : "Pehle upar Rights checkbox tick karein"}
            </span>
            <input
              type="file"
              accept="video/*"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) uploadFile(file);
                e.target.value = "";
              }}
            />
          </label>
        )}
      </div>

      {/* Queue List */}
      <div className="space-y-2.5">
        <h3 className="text-sm font-bold text-slate-300">Queue List ({sources.length})</h3>
        {sources.length === 0 ? (
          <div className="card-glass rounded-2xl p-8 text-center text-slate-400 text-sm">
            Queue abhi khaali hai. Upar se apni pehli video add karein.
          </div>
        ) : (
          sources.map((s) => (
            <div
              key={s.id}
              className="card-glass rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
            >
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  {s.is_demo && <StatusBadge status="demo" />}
                  <StatusBadge status={s.status} />
                  <span className="text-[11px] uppercase px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-semibold">
                    {s.source_type}
                  </span>
                </div>
                <p className="text-sm font-bold text-white truncate">{s.title}</p>
                <p className="text-xs text-slate-400 truncate">
                  {s.source_ref} • {formatIst(s.created_at)}
                </p>
                {s.error_hinglish && (
                  <p className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/25 rounded-lg p-2">
                    {s.error_hinglish}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {s.status === "failed" && (
                  <button
                    onClick={() => retryItem(s.id)}
                    className="px-3 py-2 rounded-xl bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-amber-200 text-xs font-bold flex items-center gap-1"
                  >
                    <RotateCcw className="w-3.5 h-3.5" /> Retry
                  </button>
                )}
                <button
                  onClick={() => removeItem(s.id)}
                  className="px-3 py-2 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-xs font-bold flex items-center gap-1"
                >
                  <Trash2 className="w-3.5 h-3.5" /> Remove
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
