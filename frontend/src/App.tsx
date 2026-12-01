import { useEffect, useState } from "react";

import { type ConnectionState, useEventStream } from "./api/eventStream";
import logoMark from "./assets/logo-mark-96.png";
import { LivePage } from "./pages/LivePage";
import { ProfilePage } from "./pages/ProfilePage";
import { SessionsPage } from "./pages/SessionsPage";

const TABS = { live: "Live", sessions: "Sessions", profile: "Safety profile" } as const;
type Tab = keyof typeof TABS;

function tabFromHash(): Tab {
  const hash = window.location.hash.replace("#", "");
  return hash in TABS ? (hash as Tab) : "live";
}

const CONNECTION: Record<ConnectionState, { label: string; dot: string }> = {
  open: { label: "Live", dot: "bg-emerald-400" },
  connecting: { label: "Connecting…", dot: "bg-amber-400" },
  closed: { label: "Live stream disconnected", dot: "bg-rose-500" },
};

export default function App() {
  const stream = useEventStream();
  const [tab, setTab] = useState<Tab>(tabFromHash);

  useEffect(() => {
    const onHashChange = () => setTab(tabFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    if (window.location.hash !== `#${tab}`) window.history.replaceState(null, "", `#${tab}`);
  }, [tab]);

  const select = (next: Tab) => setTab(next);
  const connection = CONNECTION[stream.connection];

  return (
    <div className="mx-auto flex h-screen max-w-[1600px] flex-col overflow-hidden px-4 py-4">
      <header className="mb-4 flex shrink-0 flex-wrap items-center gap-4">
        <div className="flex items-center gap-3">
          <img
            src={logoMark}
            alt="DreamGuard logo"
            className="h-10 w-10 rounded-lg ring-1 ring-slate-700"
          />
          <div>
            <h1 className="text-xl font-bold">DreamGuard</h1>
            <p className="text-xs text-slate-400">Safety supervisor for Dream-1 robot actions</p>
          </div>
        </div>
        <nav className="flex gap-1 rounded-lg bg-slate-900 p-1" aria-label="Pages">
          {(Object.keys(TABS) as Tab[]).map((key) => (
            <button
              key={key}
              type="button"
              aria-current={tab === key ? "page" : undefined}
              onClick={() => select(key)}
              className={`rounded-md px-3 py-1.5 text-sm transition ${
                tab === key ? "bg-slate-700 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {TABS[key]}
            </button>
          ))}
        </nav>
        {stream.droppedTotal > 0 && (
          <span className="ml-auto text-xs text-amber-300" role="alert">
            {stream.droppedTotal} messages dropped (slow connection)
          </span>
        )}
        <span className={`flex items-center gap-2 text-xs text-slate-400 ${stream.droppedTotal > 0 ? "" : "ml-auto"}`} role="status">
          <span className={`h-2 w-2 rounded-full ${connection.dot}`} />
          {connection.label}
        </span>
      </header>
      <main className="min-h-0 flex-1 overflow-hidden">
        {tab === "live" && <LivePage stream={stream} />}
        {tab !== "live" && (
          <div className="h-full overflow-y-auto pb-4">
            {tab === "sessions" && <SessionsPage onReplayStarted={() => select("live")} />}
            {tab === "profile" && <ProfilePage />}
          </div>
        )}
      </main>
      <footer className="shrink-0 pt-2 text-center text-[11px] text-slate-600">
        Development and simulation safety layer — not a certified safety controller.
      </footer>
    </div>
  );
}
