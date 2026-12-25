import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import Home from "./screens/Home.jsx";
import Workbench from "./screens/Workbench.jsx";
import Capture from "./screens/Capture.jsx";
import Shelf from "./screens/Shelf.jsx";
import Constellation from "./screens/Constellation.jsx";

const TABS = [
  ["home", "Home"],
  ["workbench", "Workbench"],
  ["capture", "Capture"],
  ["shelf", "Memory shelf"],
  ["map", "Memory map"],
];

export default function App() {
  const [tab, setTab] = useState("home");
  const [health, setHealth] = useState(null);
  const [memories, setMemories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [advancing, setAdvancing] = useState(false);
  const [aged, setAged] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [h, list] = await Promise.all([api.health(), api.list(true)]);
      setHealth(h);
      setMemories(list.memories || []);
    } catch {
      setHealth(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // A 30-day half-life cannot be observed in a short session, so the engine exposes
  // a way to fast-forward the clock and this button drives it.
  async function advance() {
    setAdvancing(true);
    try {
      await api.advanceTime(45);
      await refresh();
      setAged(true);
      setTab("shelf");
    } finally {
      setAdvancing(false);
    }
  }

  // Fast-forwarding is one-way and the sweep archives what falls through the
  // floor, so without a way back the only recovery is re-seeding from a terminal.
  async function restore() {
    setAdvancing(true);
    try {
      await api.restore();
      await refresh();
      setAged(false);
    } finally {
      setAdvancing(false);
    }
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          Deja<span>Vu</span>
        </div>

        <nav className="tabs">
          {TABS.map(([key, label]) => (
            <button
              key={key}
              className={"tab" + (tab === key ? " on" : "")}
              onClick={() => setTab(key)}
              aria-current={tab === key ? "page" : undefined}
            >
              {label}
            </button>
          ))}
        </nav>

        <div className="spacer" />

        <div className="statusline">
          {health ? (
            <>
              <span>
                <i className="dot up" />
                {health.llm_provider ?? "no LLM key"} · {health.embedding_backend}
              </span>
              <span>{health.memories} memories</span>
              {health.debug_endpoints && (
                <button className="timebtn" onClick={advance} disabled={advancing}>
                  {advancing ? "working…" : "advance 45 days"}
                </button>
              )}
              {aged && (
                <button className="timebtn" onClick={restore} disabled={advancing}>
                  restore
                </button>
              )}
            </>
          ) : (
            <span>
              <i className="dot down" />
              engine offline — start uvicorn
            </span>
          )}
        </div>
      </header>

      <div className="page">
        {tab === "home" && <Home onNavigate={setTab} />}
        {tab === "workbench" && <Workbench onChanged={refresh} />}
        {tab === "capture" && <Capture onChanged={refresh} />}
        {tab === "shelf" && (
          <Shelf memories={memories} onChanged={refresh} loading={loading} />
        )}
        {tab === "map" && <Constellation memories={memories} />}
      </div>
    </div>
  );
}
