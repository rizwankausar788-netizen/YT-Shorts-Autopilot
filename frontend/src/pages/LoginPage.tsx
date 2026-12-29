import React, { useState } from "react";
import { Lock, Play, ShieldCheck, Sparkles } from "lucide-react";
import { apiFetch } from "../lib/api";

interface Props {
  needsSetup: boolean;
  onSuccess: () => void;
}

export const LoginPage: React.FC<Props> = ({ needsSetup, onSuccess }) => {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (needsSetup && password !== confirmPw) {
      setError("Dono password match nahi kar rahe. Dubara likhein.");
      return;
    }
    setLoading(true);
    try {
      await apiFetch(needsSetup ? "/api/auth/setup" : "/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      onSuccess();
    } catch (err: any) {
      setError(err?.message || "Login fail hua.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-[radial-gradient(ellipse_at_top,_rgba(79,70,229,0.22),_#090d16_60%)]">
      <div className="w-full max-w-md card-glass rounded-3xl p-6 sm:p-8 shadow-2xl">
        <div className="flex flex-col items-center text-center mb-6">
          <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-rose-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-900/40 mb-3">
            <Play className="w-7 h-7 text-white fill-white" />
          </div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">YT Shorts Autopilot</h1>
          <p className="text-sm text-slate-400 mt-1">
            {needsSetup
              ? "Pehli baar setup — apna admin password banayein (koi code nahi!)"
              : "Apne channel dashboard me login karein"}
          </p>
        </div>

        <div className="flex items-start gap-2.5 p-3 rounded-2xl bg-indigo-500/10 border border-indigo-500/25 text-xs text-indigo-200 mb-5">
          <Sparkles className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
          <span>
            App <strong>DEMO Mode</strong> ke saath ready khulta hai — bina kisi token ke saare pages try kar sakte hain.
          </span>
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-sm mb-4">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Admin Username</label>
            <input
              type="text"
              required
              minLength={3}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="admin"
              className="w-full px-4 py-3 rounded-xl bg-slate-900/90 border border-slate-700 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">
              {needsSetup ? "Naya Password (min 6 characters)" : "Password"}
            </label>
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full px-4 py-3 rounded-xl bg-slate-900/90 border border-slate-700 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {needsSetup && (
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">Confirm Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={confirmPw}
                onChange={(e) => setConfirmPw(e.target.value)}
                placeholder="••••••••"
                className="w-full px-4 py-3 rounded-xl bg-slate-900/90 border border-slate-700 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 disabled:opacity-60 text-white font-bold text-base flex items-center justify-center gap-2 shadow-lg shadow-indigo-900/40 transition"
          >
            {needsSetup ? <ShieldCheck className="w-5 h-5" /> : <Lock className="w-5 h-5" />}
            {loading ? "Wait..." : needsSetup ? "Password Save & Dashboard Kholein" : "Login Karein"}
          </button>
        </form>

        <p className="text-[11px] text-slate-500 text-center mt-5">
          Security: Saari API keys server par encrypted (Fernet) store hoti hain. Browser localStorage me koi secret save nahi hota.
        </p>
      </div>
    </div>
  );
};
