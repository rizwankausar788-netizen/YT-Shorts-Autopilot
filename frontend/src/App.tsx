import React, { useCallback, useEffect, useState } from "react";
import {
  CalendarClock,
  Film,
  HelpCircle,
  History,
  LayoutDashboard,
  ListVideo,
  LogOut,
  Play,
  PlugZap,
  Settings,
  Sparkles,
  Terminal,
} from "lucide-react";
import { LogsDrawer } from "./components/LogsDrawer";
import { ToastStack, type ToastMsg } from "./components/Toast";
import { apiFetch } from "./lib/api";
import type { AuthStatus, DashboardData, TabId } from "./lib/types";
import { ClipsPage } from "./pages/ClipsPage";
import { ConnectPage } from "./pages/ConnectPage";
import { DashboardPage } from "./pages/DashboardPage";
import { HelpPage } from "./pages/HelpPage";
import { HistoryPage } from "./pages/HistoryPage";
import { LoginPage } from "./pages/LoginPage";
import { QueuePage } from "./pages/QueuePage";
import { SchedulePage } from "./pages/SchedulePage";
import { SettingsPage } from "./pages/SettingsPage";

const NAV_ITEMS: { id: TabId; label: string; short: string; icon: React.FC<{ className?: string }> }[] = [
  { id: "dashboard", label: "Dashboard", short: "Home", icon: LayoutDashboard },
  { id: "connect", label: "Connect Accounts", short: "Connect", icon: PlugZap },
  { id: "queue", label: "Source Queue", short: "Queue", icon: ListVideo },
  { id: "schedule", label: "Daily Run", short: "Schedule", icon: CalendarClock },
  { id: "clips", label: "Ready Clips", short: "Clips", icon: Film },
  { id: "history", label: "Upload History", short: "History", icon: History },
  { id: "settings", label: "Settings", short: "Settings", icon: Settings },
  { id: "help", label: "Help (Hinglish)", short: "Help", icon: HelpCircle },
];

export default function App() {
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [tab, setTab] = useState<TabId>("dashboard");
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [dashLoading, setDashLoading] = useState(false);
  const [logsOpen, setLogsOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastMsg[]>([]);

  const pushToast = useCallback((kind: "success" | "error", text: string) => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev.slice(-3), { id, kind, text }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5000);
  }, []);

  const checkAuth = useCallback(async () => {
    try {
      const res = await apiFetch<AuthStatus>("/api/auth/status");
      setAuth(res);
    } catch {
      setAuth({ needs_setup: false, authenticated: false, username: null });
    }
  }, []);

  const loadDashboard = useCallback(async () => {
    setDashLoading(true);
    try {
      const res = await apiFetch<DashboardData>("/api/dashboard");
      setDashboard(res);
    } catch {
      /* handled by auth gate */
    } finally {
      setDashLoading(false);
    }
  }, []);

  useEffect(() => {
    const urlTab = new URLSearchParams(window.location.search).get("tab") as TabId | null;
    if (urlTab && NAV_ITEMS.some((n) => n.id === urlTab)) {
      setTab(urlTab);
    }
    checkAuth();
  }, [checkAuth]);

  useEffect(() => {
    if (auth?.authenticated) {
      loadDashboard();
    }
  }, [auth?.authenticated, loadDashboard]);

  const handleRunNow = async () => {
    try {
      const res = await apiFetch<{ ok: boolean; message: string }>("/api/runs/start", { method: "POST" });
      pushToast(res.ok ? "success" : "error", res.message);
      await loadDashboard();
    } catch (err: any) {
      pushToast("error", err.message);
    }
  };

  const handleStopRun = async (runId: number) => {
    try {
      const res = await apiFetch<{ ok: boolean; message: string }>(`/api/runs/${runId}/stop`, { method: "POST" });
      pushToast(res.ok ? "success" : "error", res.message);
      await loadDashboard();
    } catch (err: any) {
      pushToast("error", err.message);
    }
  };

  const logout = async () => {
    await apiFetch("/api/auth/logout", { method: "POST" });
    setDashboard(null);
    await checkAuth();
  };

  if (!auth) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#090d16] text-slate-400 text-sm">
        Loading YT Shorts Autopilot...
      </div>
    );
  }

  if (!auth.authenticated) {
    return (
      <>
        <ToastStack toasts={toasts} onDismiss={(id) => setToasts((p) => p.filter((x) => x.id !== id))} />
        <LoginPage
          needsSetup={auth.needs_setup}
          onSuccess={async () => {
            await checkAuth();
          }}
        />
      </>
    );
  }

  return (
    <div className="min-h-screen bg-[#090d16] text-slate-100 flex">
      <ToastStack toasts={toasts} onDismiss={(id) => setToasts((p) => p.filter((x) => x.id !== id))} />
      <LogsDrawer open={logsOpen} onClose={() => setLogsOpen(false)} />

      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex w-64 shrink-0 flex-col bg-[#0c1221] border-r border-slate-800/80 p-4 sticky top-0 h-screen">
        <div className="flex items-center gap-3 px-2 py-2 mb-6">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-rose-500 to-indigo-600 flex items-center justify-center shadow-lg">
            <Play className="w-5 h-5 text-white fill-white" />
          </div>
          <div>
            <h1 className="text-base font-extrabold text-white leading-tight">YT Shorts</h1>
            <p className="text-[11px] font-semibold text-indigo-400">Autopilot Studio</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                onClick={() => setTab(id)}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition ${
                  active
                    ? "bg-indigo-600/20 text-white border border-indigo-500/40"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/50 border border-transparent"
                }`}
              >
                <Icon className={`w-4 h-4 ${active ? "text-indigo-400" : ""}`} />
                {label}
              </button>
            );
          })}
        </nav>

        <div className="pt-3 border-t border-slate-800 space-y-2">
          <button
            onClick={() => setLogsOpen(true)}
            className="w-full flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-xs font-semibold text-slate-300"
          >
            <Terminal className="w-4 h-4 text-indigo-400" /> View Logs (Redacted)
          </button>
          <button
            onClick={logout}
            className="w-full flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl hover:bg-rose-950/40 text-xs font-semibold text-slate-400 hover:text-rose-300"
          >
            <LogOut className="w-4 h-4" /> Logout ({auth.username})
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 pb-20 lg:pb-8">
        {/* Mobile Top Header */}
        <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 bg-[#0c1221]/95 backdrop-blur-md border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-rose-500 to-indigo-600 flex items-center justify-center">
              <Play className="w-4 h-4 text-white fill-white" />
            </div>
            <span className="font-extrabold text-sm text-white">YT Shorts Autopilot</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setLogsOpen(true)}
              className="p-2 rounded-lg bg-slate-800 text-slate-300"
              aria-label="Logs"
            >
              <Terminal className="w-4 h-4" />
            </button>
            <button
              onClick={logout}
              className="p-2 rounded-lg bg-slate-800 text-slate-300"
              aria-label="Logout"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </header>

        {/* DEMO Mode Banner */}
        {dashboard?.demo_items_present && (
          <div className="px-4 sm:px-6 pt-3">
            <div className="rounded-xl px-3.5 py-2.5 bg-rose-500/15 border border-rose-500/40 text-rose-100 text-xs flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-rose-300 shrink-0" />
                <span>
                  <strong>DEMO MODE ACTIVE:</strong> Sample queue aur preview clips sirf dekhne ke liye hain — YouTube par upload kabhi nahi honge.
                </span>
              </span>
              <button
                onClick={() => setTab("connect")}
                className="underline font-bold text-rose-200 hover:text-white"
              >
                Connect Live Accounts →
              </button>
            </div>
          </div>
        )}

        <main className="flex-1 w-full max-w-6xl mx-auto p-4 sm:p-6">
          {tab === "dashboard" && (
            <DashboardPage
              data={dashboard}
              loading={dashLoading}
              onNavigate={setTab}
              onRunNow={handleRunNow}
              onStopRun={handleStopRun}
              onOpenLogs={() => setLogsOpen(true)}
            />
          )}
          {tab === "connect" && <ConnectPage onToast={pushToast} onRefreshDashboard={loadDashboard} />}
          {tab === "queue" && <QueuePage onToast={pushToast} onRefreshDashboard={loadDashboard} />}
          {tab === "schedule" && <SchedulePage onToast={pushToast} onRefreshDashboard={loadDashboard} />}
          {tab === "clips" && (
            <ClipsPage
              uploadMode={dashboard?.upload_mode || "private_approve"}
              onToast={pushToast}
              onRefreshDashboard={loadDashboard}
            />
          )}
          {tab === "history" && <HistoryPage onToast={pushToast} />}
          {tab === "settings" && <SettingsPage onToast={pushToast} onRefreshDashboard={loadDashboard} />}
          {tab === "help" && <HelpPage />}
        </main>
      </div>

      {/* Mobile Bottom Nav (scrollable horizontally for all 8 pages without clutter) */}
      <nav className="lg:hidden fixed bottom-0 left-0 right-0 z-30 bg-[#0c1221]/95 backdrop-blur-md border-t border-slate-800 px-1 py-1.5 flex overflow-x-auto scrollbar-thin gap-1">
        {NAV_ITEMS.map(({ id, short, icon: Icon }) => {
          const active = tab === id;
          return (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`min-w-[60px] flex-1 flex flex-col items-center justify-center py-1.5 px-2 rounded-xl text-[10px] font-bold transition ${
                active ? "bg-indigo-600/25 text-indigo-300" : "text-slate-400"
              }`}
            >
              <Icon className="w-4 h-4 mb-0.5" />
              {short}
            </button>
          );
        })}
      </nav>
    </div>
  );
}
