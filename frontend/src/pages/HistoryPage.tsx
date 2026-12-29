import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ExternalLink, RefreshCw, UploadCloud } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { apiFetch, formatIst } from "../lib/api";
import type { ClipItem, QuotaSnapshot } from "../lib/types";

interface Props {
  onToast: (kind: "success" | "error", text: string) => void;
}

export const HistoryPage: React.FC<Props> = ({ onToast }) => {
  const [items, setItems] = useState<ClipItem[]>([]);
  const [quota, setQuota] = useState<QuotaSnapshot | null>(null);

  const load = async () => {
    try {
      const res = await apiFetch<{ items: ClipItem[]; quota: QuotaSnapshot }>("/api/history");
      setItems(res.items);
      setQuota(res.quota);
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const pollThumb = async (id: number) => {
    try {
      const res = await apiFetch<{ ok: boolean; warning?: string; message?: string }>(
        `/api/clips/${id}/poll-thumbnail`,
        { method: "POST" }
      );
      onToast(res.ok ? "success" : "error", res.warning || res.message || "Thumbnail status updated!");
      await load();
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h2 className="text-xl sm:text-2xl font-extrabold text-white">Upload History</h2>
          <p className="text-sm text-slate-400">
            Saare uploaded, processing, aur rejected Shorts ka poora record.
          </p>
        </div>
        {quota && (
          <div className="px-4 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-xs font-bold text-slate-200 flex items-center gap-2">
            <UploadCloud className="w-4 h-4 text-emerald-400" />
            Aaj Upload Quota: {quota.yt_uploads_used} / {quota.yt_uploads_limit}
          </div>
        )}
      </div>

      {items.length === 0 ? (
        <div className="card-glass rounded-2xl p-10 text-center text-slate-400 text-sm">
          Abhi koi upload history nahi hai.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <div
              key={item.id}
              className="card-glass rounded-2xl p-3.5 sm:p-4 flex items-start sm:items-center gap-3.5"
            >
              <div className="w-14 aspect-[9/16] rounded-xl overflow-hidden bg-slate-900 border border-slate-700 shrink-0">
                {item.has_thumbnail ? (
                  <img src={item.thumbnail_url} alt={item.title} className="w-full h-full object-cover" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center text-[10px] text-slate-500">9:16</div>
                )}
              </div>

              <div className="flex-1 min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  {item.is_demo && <StatusBadge status="demo" />}
                  <StatusBadge status={item.status} />
                  {item.thumbnail_applied && (
                    <span className="inline-flex items-center gap-1 text-[11px] text-emerald-300">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Thumbnail Set
                    </span>
                  )}
                  <span className="text-[11px] text-slate-400">{formatIst(item.updated_at)}</span>
                </div>
                <p className="text-sm font-bold text-white truncate">{item.title}</p>
                {item.thumbnail_warning && (
                  <p className="text-xs text-amber-200 bg-amber-500/10 border border-amber-500/30 rounded-lg p-2 flex items-start gap-1.5">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                    {item.thumbnail_warning}
                  </p>
                )}
                {item.error_hinglish && (
                  <p className="text-xs text-rose-300">{item.error_hinglish}</p>
                )}
              </div>

              <div className="flex flex-col sm:flex-row items-end sm:items-center gap-2 shrink-0">
                {item.status === "processing_yt" && !item.is_demo && (
                  <button
                    onClick={() => pollThumb(item.id)}
                    className="px-3 py-2 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-200 text-xs font-bold flex items-center gap-1"
                  >
                    <RefreshCw className="w-3.5 h-3.5" /> Check YT
                  </button>
                )}
                {item.youtube_url ? (
                  <a
                    href={item.youtube_url}
                    target="_blank"
                    rel="noreferrer"
                    className="px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold flex items-center gap-1.5"
                  >
                    Watch <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                ) : item.is_demo ? (
                  <span className="text-[11px] text-slate-400 px-2.5 py-1 rounded-lg bg-slate-800">Sample</span>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
