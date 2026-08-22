import { useState } from "react";
import { api } from "../api.js";
import { ConfidenceBar, Chips } from "../components/Bits.jsx";

// Every memory, with its confidence live. Pattern memories look different and
// name the incidents they absorbed. Archived memories stay visible but greyed:
// a memory having faded is itself worth seeing, not something to hide.
export default function Shelf({ memories, onChanged, loading }) {
  const [showArchived, setShowArchived] = useState(true);
  const [editing, setEditing] = useState(null);
  const [draft, setDraft] = useState("");

  const patterns = memories.filter((m) => m.kind === "pattern");
  const absorbed = new Set(memories.filter((m) => m.parent_id).map((m) => m.parent_id));

  const visible = memories.filter((m) => showArchived || !m.archived);

  function childrenOf(id) {
    return memories.filter((m) => m.parent_id === id);
  }

  async function saveEdit(id) {
    await api.edit(id, { title: draft });
    setEditing(null);
    onChanged?.();
  }

  async function remove(id) {
    await api.remove(id);
    onChanged?.();
  }

  return (
    <div className="inner">
      <h1 className="screen">Memory shelf</h1>
      <p className="sub">
        Everything Deja Vu is holding, with confidence as it stands right now.
        Confidence decays on a 30-day half-life unless a memory proves itself again.
      </p>

      <div
        style={{
          display: "flex",
          gap: 16,
          alignItems: "center",
          marginBottom: 20,
          fontFamily: "var(--mono)",
          fontSize: 11,
          color: "var(--muted)",
        }}
      >
        <span>{memories.filter((m) => !m.archived).length} active</span>
        <span>{patterns.length} patterns</span>
        <span>{memories.filter((m) => m.archived).length} archived</span>
        <button className="timebtn" onClick={() => setShowArchived((v) => !v)}>
          {showArchived ? "hide archived" : "show archived"}
        </button>
      </div>

      {loading && <p className="sub">Loading…</p>}

      {!loading && visible.length === 0 && (
        <div className="empty">
          Nothing remembered yet. Capture a mistake, or paste one into the Workbench.
        </div>
      )}

      <div className="cards">
        {visible.map((m) => {
          const kids = m.kind === "pattern" ? childrenOf(m.id) : [];
          return (
            <article
              key={m.id}
              className={
                "card" +
                (m.kind === "pattern" ? " pattern" : "") +
                (m.archived ? " archived" : "")
              }
            >
              {m.kind === "pattern" && (
                <span className="absorbed">
                  Pattern · consolidated from {kids.length || absorbed.size} incidents
                </span>
              )}

              {editing === m.id ? (
                <div className="attempts-row">
                  <input value={draft} onChange={(e) => setDraft(e.target.value)} />
                  <button className="mini" onClick={() => saveEdit(m.id)}>
                    ✓
                  </button>
                </div>
              ) : (
                <h4>{m.title}</h4>
              )}

              <ConfidenceBar value={m.confidence} />

              <Chips fingerprint={m.fingerprint} limit={2} />

              {m.resolution && <div className="fix">{m.resolution}</div>}

              {m.failed_attempts?.length > 0 && (
                <div className="tried" style={{ margin: 0 }}>
                  tried:{" "}
                  {m.failed_attempts.map((a, i) => (
                    <span key={a}>
                      {i > 0 && ", "}
                      <s>{a}</s>
                    </span>
                  ))}
                </div>
              )}

              {kids.length > 0 && (
                <details>
                  <summary className="absorbed" style={{ cursor: "pointer" }}>
                    the incidents underneath
                  </summary>
                  <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 12.5 }}>
                    {kids.map((k) => (
                      <li key={k.id} style={{ color: "var(--muted)" }}>
                        {k.title}
                      </li>
                    ))}
                  </ul>
                </details>
              )}

              <div className="card-foot">
                <button
                  onClick={async () => {
                    await api.confirm(m.id);
                    onChanged?.();
                  }}
                >
                  confirm
                </button>
                <button
                  onClick={() => {
                    setEditing(m.id);
                    setDraft(m.title);
                  }}
                >
                  edit
                </button>
                <button className="danger" onClick={() => remove(m.id)}>
                  delete
                </button>
                <span
                  style={{
                    marginLeft: "auto",
                    fontFamily: "var(--mono)",
                    fontSize: 10.5,
                    color: "var(--muted)",
                    alignSelf: "center",
                  }}
                >
                  {m.age_days}d · {m.hit_count} hits
                </span>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
