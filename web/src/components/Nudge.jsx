import { useState } from "react";
import { api } from "../api.js";
import { ConfidenceBar, Chips } from "./Bits.jsx";

// The nudge is the product. It arrives unasked, states how sure it is, and says
// why it matched — a bare list of similar text would be a search result instead.
export default function Nudge({ hit, onFeedback }) {
  const [answered, setAnswered] = useState(null);
  const [busy, setBusy] = useState(false);

  const isPattern = hit.kind === "pattern";

  async function respond(kind) {
    setBusy(true);
    try {
      const res = kind === "yes" ? await api.confirm(hit.id) : await api.reject(hit.id);
      setAnswered(kind);
      onFeedback?.(kind, res);
    } catch {
      setBusy(false);
    }
  }

  return (
    <article className={"nudge" + (isPattern ? " pattern" : "")}>
      <header className="nudge-head">
        <span className="nudge-kind">
          {isPattern ? "Pattern you keep repeating" : "You have seen this before"}
        </span>
        <span className="nudge-age">match {hit.score.toFixed(2)}</span>
      </header>

      <h3 className="nudge-title">{hit.title}</h3>

      <ConfidenceBar value={hit.confidence} label="how confident this memory is" />

      {hit.reasons?.length > 0 && (
        <p className="nudge-why">
          why this surfaced:{" "}
          {hit.reasons.map((r, i) => (
            <span key={r}>
              {i > 0 && " · "}
              <b>{r}</b>
            </span>
          ))}
        </p>
      )}

      <Chips fingerprint={hit.fingerprint} limit={3} />

      {hit.resolution && <div className="nudge-fix">{hit.resolution}</div>}

      {hit.failed_attempts?.length > 0 && (
        <div className="tried">
          You already tried{" "}
          {hit.failed_attempts.map((a, i) => (
            <span key={a}>
              {i > 0 && ", "}
              <s>{a}</s>
            </span>
          ))}
          {" — neither worked. The fix above did."}
        </div>
      )}

      <div className="nudge-actions">
        {answered ? (
          <span className="nudge-why" style={{ margin: 0 }}>
            {answered === "yes"
              ? "Reinforced — confidence restored, decay clock reset."
              : "Weakened. It will fade faster now."}
          </span>
        ) : (
          <>
            <button className="act yes" disabled={busy} onClick={() => respond("yes")}>
              This helped
            </button>
            <button className="act no" disabled={busy} onClick={() => respond("no")}>
              Not relevant
            </button>
          </>
        )}
      </div>
    </article>
  );
}
