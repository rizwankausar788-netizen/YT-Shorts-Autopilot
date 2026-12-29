import React, { useEffect, useState } from "react";
import { Check, Flame, RotateCcw, Save, XCircle } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { apiFetch } from "../lib/api";
import type { ClipItem } from "../lib/types";

interface Props {
  uploadMode: string;
  onToast: (kind: "success" | "error", text: string) => void;
  onRefreshDashboard: () => void;
}

export const ClipsPage: React.FC<Props> = ({ uploadMode, onToast, onRefreshDashboard }) => {
  const [clips, setClips] = useState<ClipItem[]>([]);
  const [drafts, setDrafts] = useState<Record<number, Partial<ClipItem>>>({});
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = async () => {
    try {
      const res = await apiFetch<{ clips: ClipItem[] }>("/api/clips?status_filter=ready_queue");
      setClips(res.clips);
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const getField = <K extends keyof ClipItem>(clip: ClipItem, field: K): ClipItem[K] => {
    const d = drafts[clip.id];
    if (d && field in d) return d[field] as ClipItem[K];
    return clip[field];
  };

  const setField = (clipId: number, field: keyof ClipItem, value: any) => {
    setDrafts((prev) => ({
      ...prev,
      [clipId]: { ...prev[clipId], [field]: value },
    }));
  };

  const saveEdit = async (clip: ClipItem) => {
    const d = drafts[clip.id] || {};
    setBusyId(clip.id);
    try {
      await apiFetch(`/api/clips/${clip.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: d.title ?? clip.title,
          description: d.description ?? clip.description,
          pinned_comment: d.pinned_comment ?? clip.pinned_comment,
          ai_disclosure: d.ai_disclosure ?? clip.ai_disclosure,
          made_for_kids: d.made_for_kids ?? clip.made_for_kids,
        }),
      });
      onToast("success", "Clip title/details save ho gaye!");
      await load();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setBusyId(null);
    }
  };

  const approveClip = async (clip: ClipItem) => {
    setBusyId(clip.id);
    try {
      const res = await apiFetch<{ message?: string }>(`/api/clips/${clip.id}/approve`, { method: "POST" });
      onToast("success", res.message || "Approved & upload started!");
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setBusyId(null);
    }
  };

  const rejectClip = async (clip: ClipItem) => {
    setBusyId(clip.id);
    try {
      await apiFetch(`/api/clips/${clip.id}/reject`, { method: "POST" });
      onToast("success", "Clip reject ho gaya.");
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setBusyId(null);
    }
  };

  const retryClip = async (clip: ClipItem) => {
    setBusyId(clip.id);
    try {
      const res = await apiFetch<{ ok: boolean; message?: string }>(`/api/clips/${clip.id}/retry-upload`, {
        method: "POST",
      });
      onToast(res.ok ? "success" : "error", res.message || "Retry triggered.");
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl sm:text-2xl font-extrabold text-white">Ready Clips</h2>
        <p className="text-sm text-slate-400">
          Current Upload Mode:{" "}
          <strong className="text-indigo-300">
            {uploadMode === "private_approve" ? "Private (Approve First)" : uploadMode}
          </strong>{" "}
          — Preview dekhein, title/description edit karein aur Approve ya Reject karein.
        </p>
      </div>

      {clips.length === 0 ? (
        <div className="card-glass rounded-2xl p-10 text-center text-slate-400 text-sm">
          Abhi koi ready Short approval queue me nahi hai.
        </div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
          {clips.map((clip) => (
            <div key={clip.id} className="card-glass rounded-2xl p-4 sm:p-5 flex flex-col sm:flex-row gap-4">
              {/* Vertical 9:16 Preview */}
              <div className="w-full sm:w-44 shrink-0">
                <div className="relative aspect-[9/16] rounded-2xl overflow-hidden bg-slate-900 border border-slate-700">
                  {clip.has_video ? (
                    <video
                      src={clip.video_url}
                      poster={clip.has_thumbnail ? clip.thumbnail_url : undefined}
                      controls
                      playsInline
                      preload="metadata"
                      className="w-full h-full object-cover"
                    />
                  ) : clip.has_thumbnail ? (
                    <img src={clip.thumbnail_url} alt={clip.title} className="w-full h-full object-cover" />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center text-xs text-slate-500">
                      9:16 Preview
                    </div>
                  )}
                  <div className="absolute top-2 left-2 flex gap-1.5 pointer-events-none">
                    {clip.is_demo && <StatusBadge status="demo" />}
                  </div>
                  <div className="absolute top-2 right-2 px-2 py-1 rounded-full bg-black/75 text-amber-300 text-xs font-extrabold flex items-center gap-1 pointer-events-none">
                    <Flame className="w-3.5 h-3.5" /> {clip.viral_score}
                  </div>
                </div>
                <p
                  className="text-[11px] text-slate-400 text-center mt-1.5 line-clamp-2"
                  title={clip.score_reason}
                >
                  {clip.duration_sec.toFixed(0)}s • {clip.score_reason}
                </p>
              </div>

              {/* Editable Metadata & Actions */}
              <div className="flex-1 min-w-0 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={clip.status} />
                  {clip.drive_video_id && (
                    <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/25">
                      Drive Backup OK
                    </span>
                  )}
                </div>

                <div>
                  <label className="text-[11px] font-semibold text-slate-400">Title (max 100 chars)</label>
                  <input
                    type="text"
                    value={getField(clip, "title")}
                    onChange={(e) => setField(clip.id, "title", e.target.value)}
                    className="w-full mt-1 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
                  />
                </div>

                <div>
                  <label className="text-[11px] font-semibold text-slate-400">Description</label>
                  <textarea
                    rows={2}
                    value={getField(clip, "description")}
                    onChange={(e) => setField(clip.id, "description", e.target.value)}
                    className="w-full mt-1 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs text-white"
                  />
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {clip.hashtags.map((t, i) => (
                    <span key={i} className="text-[11px] px-2 py-0.5 rounded-full bg-indigo-500/15 text-indigo-300">
                      {t}
                    </span>
                  ))}
                </div>

                <div className="flex flex-wrap gap-4 text-xs text-slate-300">
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(getField(clip, "ai_disclosure"))}
                      onChange={(e) => setField(clip.id, "ai_disclosure", e.target.checked)}
                      className="accent-indigo-500"
                    />
                    AI-generated disclosure
                  </label>
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(getField(clip, "made_for_kids"))}
                      onChange={(e) => setField(clip.id, "made_for_kids", e.target.checked)}
                      className="accent-indigo-500"
                    />
                    Made for Kids
                  </label>
                </div>

                {clip.error_hinglish && (
                  <p className="text-xs text-rose-200 bg-rose-500/10 border border-rose-500/30 rounded-xl p-2">
                    {clip.error_hinglish}
                  </p>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    disabled={busyId === clip.id}
                    onClick={() => saveEdit(clip)}
                    className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-600 text-slate-100 text-xs font-bold flex items-center gap-1"
                  >
                    <Save className="w-3.5 h-3.5" /> Save
                  </button>
                  {clip.status === "failed" || clip.status === "quota_paused" ? (
                    <button
                      disabled={busyId === clip.id}
                      onClick={() => retryClip(clip)}
                      className="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-xs font-bold flex items-center gap-1"
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> Retry Upload
                    </button>
                  ) : (
                    <button
                      disabled={busyId === clip.id}
                      onClick={() => approveClip(clip)}
                      title={clip.is_demo ? "DEMO clips YouTube par upload nahi hote" : "Approve & Upload to YouTube"}
                      className={`px-4 py-2 rounded-xl text-white text-xs font-bold flex items-center gap-1 ${
                        clip.is_demo
                          ? "bg-slate-700 hover:bg-slate-600 opacity-80"
                          : "bg-emerald-600 hover:bg-emerald-500"
                      }`}
                    >
                      <Check className="w-3.5 h-3.5" /> {clip.is_demo ? "Approve (DEMO Locked)" : "Approve & Upload"}
                    </button>
                  )}
                  <button
                    disabled={busyId === clip.id}
                    onClick={() => rejectClip(clip)}
                    className="px-3.5 py-2 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-xs font-bold flex items-center gap-1"
                  >
                    <XCircle className="w-3.5 h-3.5" /> Reject
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
