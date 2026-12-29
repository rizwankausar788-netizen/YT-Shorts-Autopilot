import React from "react";
import { CheckCircle2, AlertCircle, X } from "lucide-react";

export interface ToastMsg {
  id: number;
  kind: "success" | "error";
  text: string;
}

export const ToastStack: React.FC<{ toasts: ToastMsg[]; onDismiss: (id: number) => void }> = ({
  toasts,
  onDismiss,
}) => {
  if (!toasts.length) return null;
  return (
    <div className="fixed top-4 right-4 left-4 sm:left-auto sm:w-96 z-50 space-y-2 pointer-events-none">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`pointer-events-auto flex items-start gap-2.5 p-3.5 rounded-2xl border shadow-xl backdrop-blur-md text-sm font-medium ${
            t.kind === "success"
              ? "bg-emerald-950/90 border-emerald-500/40 text-emerald-100"
              : "bg-rose-950/90 border-rose-500/40 text-rose-100"
          }`}
        >
          {t.kind === "success" ? (
            <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
          ) : (
            <AlertCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
          )}
          <span className="flex-1 leading-snug">{t.text}</span>
          <button onClick={() => onDismiss(t.id)} className="opacity-70 hover:opacity-100">
            <X className="w-4 h-4" />
          </button>
        </div>
      ))}
    </div>
  );
};
