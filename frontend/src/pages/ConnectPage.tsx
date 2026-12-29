import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  ExternalLink,
  FolderPlus,
  KeyRound,
  RefreshCw,
  Shield,
  Trash2,
  Upload,
} from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { apiFetch } from "../lib/api";
import type { ConnectionInfo } from "../lib/types";

interface Props {
  onToast: (kind: "success" | "error", text: string) => void;
  onRefreshDashboard: () => void;
}

const GuideBox: React.FC<{ title: string; steps: string[]; warning?: string }> = ({
  title,
  steps,
  warning,
}) => {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-xl bg-slate-900/70 border border-slate-800 overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="w-full px-3.5 py-2.5 flex items-center justify-between text-xs font-semibold text-indigo-300 hover:bg-slate-800/60"
      >
        <span>{title}</span>
        {open ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
      </button>
      {open && (
        <div className="px-3.5 pb-3.5 pt-1 space-y-2 text-xs text-slate-300 leading-relaxed">
          <ol className="list-decimal list-inside space-y-1.5">
            {steps.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ol>
          {warning && (
            <div className="mt-2 flex items-start gap-2 p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-200">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{warning}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export const ConnectPage: React.FC<Props> = ({ onToast, onRefreshDashboard }) => {
  const [connections, setConnections] = useState<ConnectionInfo[]>([]);
  const [redirectUri, setRedirectUri] = useState("");
  const [defaultGroqModels, setDefaultGroqModels] = useState<string[]>(["openai/gpt-oss-120b", "openai/gpt-oss-20b"]);
  const [defaultGeminiModels, setDefaultGeminiModels] = useState<string[]>(["gemini-3.5-flash-lite", "gemini-3.8-flash"]);
  const [busy, setBusy] = useState<string>("");
  const [copied, setCopied] = useState(false);

  // Inputs (cleared immediately after save — never stored in localStorage)
  const [kgUser, setKgUser] = useState("");
  const [kgToken, setKgToken] = useState("");
  const [gClientId, setGClientId] = useState("");
  const [gClientSecret, setGClientSecret] = useState("");
  const [groqKey, setGroqKey] = useState("");
  const [groqModel, setGroqModel] = useState("openai/gpt-oss-120b");
  const [geminiKey, setGeminiKey] = useState("");
  const [geminiModel, setGeminiModel] = useState("gemini-3.5-flash-lite");

  const load = async () => {
    try {
      const res = await apiFetch<{
        connections: ConnectionInfo[];
        redirect_uri: string;
        default_groq_models: string[];
        default_gemini_models: string[];
      }>("/api/connections");
      setConnections(res.connections);
      setRedirectUri(res.redirect_uri);
      setDefaultGroqModels(res.default_groq_models);
      setDefaultGeminiModels(res.default_gemini_models);
      const groq = res.connections.find((c) => c.provider === "groq");
      if (groq?.selected_model) setGroqModel(groq.selected_model);
      const gem = res.connections.find((c) => c.provider === "gemini");
      if (gem?.selected_model) setGeminiModel(gem.selected_model);
    } catch (err: any) {
      onToast("error", err.message);
    }
  };

  useEffect(() => {
    load();
    const params = new URLSearchParams(window.location.search);
    const oauth = params.get("oauth");
    if (oauth === "success") {
      onToast("success", "YouTube & Google Drive successfully connect ho gaye!");
      window.history.replaceState({}, "", "/");
    } else if (oauth === "error") {
      onToast("error", params.get("msg") || "Google login fail hua. Dubara try karein.");
      window.history.replaceState({}, "", "/");
    }
  }, []);

  const byId = (id: ConnectionInfo["provider"]) => connections.find((c) => c.provider === id);

  const runAction = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try {
      await fn();
      await load();
      onRefreshDashboard();
    } catch (err: any) {
      onToast("error", err.message);
    } finally {
      setBusy("");
    }
  };

  const copyRedirect = async () => {
    try {
      await navigator.clipboard.writeText(redirectUri);
      setCopied(true);
      onToast("success", "Redirect URI copy ho gaya!");
      setTimeout(() => setCopied(false), 2000);
    } catch {
      onToast("error", "Manual select karke copy karein.");
    }
  };

  const kaggle = byId("kaggle");
  const google = byId("google");
  const groq = byId("groq");
  const gemini = byId("gemini");

  const groqModels: string[] =
    (groq?.extra?.available_models as string[] | undefined)?.length
      ? groq!.extra.available_models
      : defaultGroqModels;
  const geminiModels: string[] =
    (gemini?.extra?.available_models as string[] | undefined)?.length
      ? gemini!.extra.available_models
      : defaultGeminiModels;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl sm:text-2xl font-extrabold text-white">Connect Accounts (Setup Wizard)</h2>
        <p className="text-sm text-slate-400 mt-1 flex items-center gap-1.5">
          <Shield className="w-4 h-4 text-emerald-400" />
          Saare tokens encrypted (Fernet) store hote hain. Kisi{" "}
          <code className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-200 text-xs">.env</code>{" "}
          ya config file ko haath lagane ki zaroorat nahi!
        </p>
      </div>

      {/* 1. KAGGLE */}
      <div className="card-glass rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="text-lg font-bold text-white">1. Kaggle (Free GPU Engine)</h3>
            <p className="text-xs text-slate-400">
              Auto clipping, captions aur 9:16 video rendering Kaggle ke free GPU par hota hai.
            </p>
          </div>
          <StatusBadge status={kaggle?.status || "disconnected"} />
        </div>

        <GuideBox
          title="Hinglish Guide: Kaggle API Token kaise banayein?"
          steps={[
            "Neeche 'Open Kaggle Settings' button dabakar login karein.",
            "Settings me phone number verify karein (GPU aur Internet access ke liye zaroori hai).",
            "'API' section me jaakar 'Create New Token' dabayein (ya API Token copy karein).",
            "Ya to username + token neeche paste karein, ya seedha downloaded kaggle.json file upload karein.",
            "'Save' ke baad 'Test Connection' dabakar green status confirm karein.",
          ]}
          warning="Kaggle par phone verification bina GPU/Internet enable nahi hota. Kuch accounts me API-pushed notebooks ke liye Internet platform limit ho sakti hai."
        />

        <a
          href="https://www.kaggle.com/settings"
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/30 text-sky-300 text-sm font-semibold"
        >
          Open Kaggle Settings <ExternalLink className="w-4 h-4" />
        </a>

        {kaggle?.masked_summary && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-xs text-emerald-200 flex items-center justify-between gap-2">
            <span>Saved: <strong>{kaggle.masked_summary}</strong></span>
            {kaggle.account_label && <span>User: {kaggle.account_label}</span>}
          </div>
        )}
        {kaggle?.last_error_hinglish && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-200">
            {kaggle.last_error_hinglish}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <input
            type="text"
            value={kgUser}
            onChange={(e) => setKgUser(e.target.value)}
            placeholder="Kaggle Username"
            className="px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
          />
          <input
            type="password"
            value={kgToken}
            onChange={(e) => setKgToken(e.target.value)}
            placeholder="Paste API Token / Key"
            className="px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            disabled={busy === "kg-save"}
            onClick={() =>
              runAction("kg-save", async () => {
                const res = await apiFetch("/api/connections/kaggle", {
                  method: "POST",
                  body: JSON.stringify({ username: kgUser, token: kgToken }),
                });
                setKgUser("");
                setKgToken("");
                onToast("success", res.message);
              })
            }
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-bold flex items-center gap-1.5"
          >
            <KeyRound className="w-4 h-4" /> Connect / Save
          </button>

          <label className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-600 text-slate-200 text-sm font-semibold flex items-center gap-1.5 cursor-pointer">
            <Upload className="w-4 h-4" /> Upload kaggle.json
            <input
              type="file"
              accept=".json,application/json"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                runAction("kg-json", async () => {
                  const fd = new FormData();
                  fd.append("file", file);
                  const res = await apiFetch("/api/connections/kaggle/upload-json", { method: "POST", body: fd });
                  onToast("success", res.message);
                });
                e.target.value = "";
              }}
            />
          </label>

          <button
            disabled={busy === "kg-test"}
            onClick={() =>
              runAction("kg-test", async () => {
                const res = await apiFetch<{ ok: boolean; message: string }>("/api/connections/kaggle/test", {
                  method: "POST",
                });
                onToast(res.ok ? "success" : "error", res.message);
              })
            }
            className="px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-bold flex items-center gap-1.5"
          >
            <RefreshCw className={`w-4 h-4 ${busy === "kg-test" ? "animate-spin" : ""}`} /> Test Connection
          </button>

          {kaggle?.has_credentials && (
            <button
              onClick={() =>
                runAction("kg-del", async () => {
                  await apiFetch("/api/connections/kaggle", { method: "DELETE" });
                  onToast("success", "Kaggle disconnect kar diya gaya.");
                })
              }
              className="px-3.5 py-2.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-sm font-semibold flex items-center gap-1.5"
            >
              <Trash2 className="w-4 h-4" /> Disconnect
            </button>
          )}
        </div>
      </div>

      {/* 2. YOUTUBE + GOOGLE DRIVE */}
      <div className="card-glass rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="flex items-center gap-3">
            {google?.avatar_url && (
              <img
                src={google.avatar_url}
                alt={google.account_label}
                className="w-11 h-11 rounded-full border border-emerald-400/50 object-cover"
              />
            )}
            <div>
              <h3 className="text-lg font-bold text-white">2. YouTube + Google Drive (OAuth)</h3>
              <p className="text-xs text-slate-400">
                {google?.status === "connected" && google.account_label
                  ? `Connected Channel: ${google.account_label}`
                  : "Auto upload, thumbnails aur Google Drive backup ke liye connect karein."}
              </p>
            </div>
          </div>
          <StatusBadge status={google?.status || "disconnected"} />
        </div>

        {/* Exact Redirect URI with Copy button */}
        <div className="p-3 rounded-xl bg-slate-900 border border-indigo-500/30">
          <p className="text-[11px] font-bold text-indigo-300 uppercase tracking-wide mb-1">
            Authorized Redirect URI (Google Cloud me exactly ye paste karein):
          </p>
          <div className="flex items-center gap-2">
            <code className="flex-1 text-xs text-slate-100 bg-black/40 px-3 py-2 rounded-lg overflow-x-auto whitespace-nowrap">
              {redirectUri || "Loading..."}
            </code>
            <button
              type="button"
              onClick={copyRedirect}
              className="shrink-0 px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-1"
            >
              {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />} Copy
            </button>
          </div>
        </div>

        <GuideBox
          title="Hinglish Guide: Google Cloud Project + YouTube + Drive API setup"
          steps={[
            "Neeche 'Open Google Cloud Console' button dabakar naya project banayein (e.g. YT-Shorts-Autopilot).",
            "'APIs & Services > Library' me jaakar 'YouTube Data API v3' AUR 'Google Drive API' dono ENABLE karein.",
            "'OAuth consent screen' me External select karein, app name aur apna email fill karein.",
            "BAHUT ZAROORI: OAuth app ko 'Publish App' karke 'In production' status me daalein (warna 7 din baad token expire hoga!).",
            "'Credentials > Create Credentials > OAuth client ID' > Type: 'Web application' select karein.",
            "Upar wala exact Redirect URI 'Authorized redirect URIs' me paste karke Save karein.",
            "Client ID aur Client Secret neeche paste karke Save karein, fir bada 'Connect YouTube & Drive' button dabayein.",
          ]}
          warning="Testing mode me Google refresh tokens lagbhag 7 din baad expire ho jaate hain! Isliye OAuth consent screen me app ko 'In production' publish karna zaroori hai."
        />

        <div className="flex flex-wrap gap-2">
          <a
            href="https://console.cloud.google.com/apis/dashboard"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-200 text-xs font-semibold"
          >
            Open Google Cloud Console <ExternalLink className="w-3.5 h-3.5" />
          </a>
          <a
            href="https://console.cloud.google.com/apis/credentials/consent"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/30 text-amber-200 text-xs font-semibold"
          >
            OAuth Consent Screen <ExternalLink className="w-3.5 h-3.5" />
          </a>
        </div>

        {google?.masked_summary && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-xs text-emerald-200">
            Saved: <strong>{google.masked_summary}</strong>
            {google.extra?.drive_email && ` • Drive: ${google.extra.drive_email}`}
          </div>
        )}
        {google?.last_error_hinglish && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-200">
            {google.last_error_hinglish}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <input
            type="text"
            value={gClientId}
            onChange={(e) => setGClientId(e.target.value)}
            placeholder="Paste Google Client ID"
            className="px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
          />
          <input
            type="password"
            value={gClientSecret}
            onChange={(e) => setGClientSecret(e.target.value)}
            placeholder="Paste Google Client Secret"
            className="px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            disabled={busy === "g-save"}
            onClick={() =>
              runAction("g-save", async () => {
                const res = await apiFetch("/api/connections/google/credentials", {
                  method: "POST",
                  body: JSON.stringify({ client_id: gClientId, client_secret: gClientSecret }),
                });
                setGClientId("");
                setGClientSecret("");
                onToast("success", res.message);
              })
            }
            className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-600 text-white text-sm font-semibold"
          >
            1. Save Client ID/Secret
          </button>

          <button
            disabled={busy === "g-oauth"}
            onClick={() =>
              runAction("g-oauth", async () => {
                const res = await apiFetch<{ authorize_url: string }>("/api/connections/google/authorize");
                window.location.href = res.authorize_url;
              })
            }
            className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-rose-600 to-red-600 hover:from-rose-500 hover:to-red-500 text-white text-sm font-bold flex items-center gap-1.5 shadow-lg shadow-rose-950/50"
          >
            2. Connect YouTube & Drive <ExternalLink className="w-4 h-4" />
          </button>

          <button
            disabled={busy === "g-test"}
            onClick={() =>
              runAction("g-test", async () => {
                const res = await apiFetch<{ ok: boolean; message: string }>("/api/connections/google/test", {
                  method: "POST",
                });
                onToast(res.ok ? "success" : "error", res.message);
              })
            }
            className="px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-bold flex items-center gap-1.5"
          >
            <RefreshCw className={`w-4 h-4 ${busy === "g-test" ? "animate-spin" : ""}`} /> Test
          </button>

          {google?.status === "connected" && (
            <button
              disabled={busy === "g-folders"}
              onClick={() =>
                runAction("g-folders", async () => {
                  const res = await apiFetch<{ message: string }>("/api/connections/google/drive-folders/ensure", {
                    method: "POST",
                  });
                  onToast("success", res.message);
                })
              }
              className="px-4 py-2.5 rounded-xl bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-500/40 text-indigo-200 text-sm font-semibold flex items-center gap-1.5"
            >
              <FolderPlus className="w-4 h-4" /> Create Input/Output Folders
            </button>
          )}

          {google?.has_credentials && (
            <button
              onClick={() =>
                runAction("g-del", async () => {
                  await apiFetch("/api/connections/google", { method: "DELETE" });
                  onToast("success", "Google/YouTube disconnect kar diya gaya.");
                })
              }
              className="px-3.5 py-2.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-sm font-semibold flex items-center gap-1.5"
            >
              <Trash2 className="w-4 h-4" /> Disconnect
            </button>
          )}
        </div>
      </div>

      {/* 3. GROQ API */}
      <div className="card-glass rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="text-lg font-bold text-white">3. Groq API Key (Viral Scoring + Title/Description)</h3>
            <p className="text-xs text-slate-400">Fast free-tier AI jo best viral moments aur Hinglish titles likhta hai.</p>
          </div>
          <StatusBadge status={groq?.status || "disconnected"} />
        </div>

        <GuideBox
          title="Hinglish Guide: Groq API Key kaise lein?"
          steps={[
            "'Open Groq Console' dabakar Google se free account banayein.",
            "'API Keys' me jaakar 'Create API Key' click karein.",
            "Key copy karke neeche paste karein aur Save dabayein.",
            "'Test Connection' dabate hi active models ka live dropdown load ho jaayega.",
          ]}
        />

        <a
          href="https://console.groq.com/keys"
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-orange-500/15 hover:bg-orange-500/25 border border-orange-500/30 text-orange-200 text-xs font-semibold"
        >
          Open Groq Console <ExternalLink className="w-3.5 h-3.5" />
        </a>

        {groq?.masked_summary && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-xs text-emerald-200">
            Saved: <strong>{groq.masked_summary}</strong> • Model: <strong>{groq.selected_model}</strong>
          </div>
        )}
        {groq?.last_error_hinglish && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-200">
            {groq.last_error_hinglish}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <input
            type="password"
            value={groqKey}
            onChange={(e) => setGroqKey(e.target.value)}
            placeholder={groq?.has_credentials ? "Nayi key paste karein (ya blank chhodein)" : "Paste Groq API Key (gsk_...)"}
            className="px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
          />
          <select
            value={groqModel}
            onChange={(e) => setGroqModel(e.target.value)}
            className="px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
          >
            {groqModels.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            disabled={busy === "groq-save"}
            onClick={() =>
              runAction("groq-save", async () => {
                const res = await apiFetch("/api/connections/groq", {
                  method: "POST",
                  body: JSON.stringify({ api_key: groqKey, model: groqModel }),
                });
                setGroqKey("");
                onToast("success", res.message);
              })
            }
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-bold"
          >
            Save Groq
          </button>
          <button
            disabled={busy === "groq-test"}
            onClick={() =>
              runAction("groq-test", async () => {
                const res = await apiFetch<{ ok: boolean; message: string }>("/api/connections/groq/test", {
                  method: "POST",
                });
                onToast(res.ok ? "success" : "error", res.message);
              })
            }
            className="px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-bold flex items-center gap-1.5"
          >
            <RefreshCw className={`w-4 h-4 ${busy === "groq-test" ? "animate-spin" : ""}`} /> Test & Load Models
          </button>
          {groq?.has_credentials && (
            <button
              onClick={() =>
                runAction("groq-del", async () => {
                  await apiFetch("/api/connections/groq", { method: "DELETE" });
                  onToast("success", "Groq key delete ho gayi.");
                })
              }
              className="px-3.5 py-2.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-sm font-semibold"
            >
              Delete
            </button>
          )}
        </div>
      </div>

      {/* 4. GEMINI OPTIONAL FALLBACK */}
      <div className="card-glass rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="text-lg font-bold text-white">4. Gemini API Key (Optional Backup AI)</h3>
            <p className="text-xs text-slate-400">Agar Groq limit hit ho jaaye to app automatically Gemini use karega.</p>
          </div>
          <StatusBadge status={gemini?.status || "disconnected"} />
        </div>

        <GuideBox
          title="Hinglish Guide: Google AI Studio se Gemini Key"
          steps={[
            "'Open Google AI Studio' dabakar 'Get API Key' click karein.",
            "Nayi API key banakar copy karein aur yahan paste karke Save dabayein.",
            "'Test Connection' se verify karein aur model choose karein.",
          ]}
        />

        <a
          href="https://aistudio.google.com/app/apikey"
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-500/15 hover:bg-blue-500/25 border border-blue-500/30 text-blue-200 text-xs font-semibold"
        >
          Open Google AI Studio <ExternalLink className="w-3.5 h-3.5" />
        </a>

        {gemini?.masked_summary && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-xs text-emerald-200">
            Saved: <strong>{gemini.masked_summary}</strong> • Model: <strong>{gemini.selected_model}</strong>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <input
            type="password"
            value={geminiKey}
            onChange={(e) => setGeminiKey(e.target.value)}
            placeholder={gemini?.has_credentials ? "Nayi key paste karein (optional)" : "Paste Gemini API Key"}
            className="px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
          />
          <select
            value={geminiModel}
            onChange={(e) => setGeminiModel(e.target.value)}
            className="px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white"
          >
            {geminiModels.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            disabled={busy === "gem-save"}
            onClick={() =>
              runAction("gem-save", async () => {
                const res = await apiFetch("/api/connections/gemini", {
                  method: "POST",
                  body: JSON.stringify({ api_key: geminiKey, model: geminiModel }),
                });
                setGeminiKey("");
                onToast("success", res.message);
              })
            }
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-bold"
          >
            Save Gemini
          </button>
          <button
            disabled={busy === "gem-test"}
            onClick={() =>
              runAction("gem-test", async () => {
                const res = await apiFetch<{ ok: boolean; message: string }>("/api/connections/gemini/test", {
                  method: "POST",
                });
                onToast(res.ok ? "success" : "error", res.message);
              })
            }
            className="px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-bold flex items-center gap-1.5"
          >
            <RefreshCw className={`w-4 h-4 ${busy === "gem-test" ? "animate-spin" : ""}`} /> Test & Load Models
          </button>
          {gemini?.has_credentials && (
            <button
              onClick={() =>
                runAction("gem-del", async () => {
                  await apiFetch("/api/connections/gemini", { method: "DELETE" });
                  onToast("success", "Gemini key delete ho gayi.");
                })
              }
              className="px-3.5 py-2.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-sm font-semibold"
            >
              Delete
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
