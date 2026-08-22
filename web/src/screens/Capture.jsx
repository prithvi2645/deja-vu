import { useState } from "react";
import { api } from "../api.js";
import { Chips, Spinner } from "../components/Bits.jsx";

// Capture shows its working. The fingerprint and the triage verdict appear after
// save, because a system that visibly refuses to remember a typo is far more
// convincing than one that silently hoards everything.
export default function Capture({ onChanged }) {
  const [context, setContext] = useState("");
  const [errorText, setErrorText] = useState("");
  const [resolution, setResolution] = useState("");
  const [attempts, setAttempts] = useState([""]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  const canSave = (errorText.trim() || context.trim()) && !busy;

  function setAttempt(i, value) {
    setAttempts((a) => a.map((x, j) => (j === i ? value : x)));
  }

  async function save() {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const res = await api.capture({
        context: context.trim(),
        error_text: errorText.trim(),
        resolution: resolution.trim(),
        failed_attempts: attempts.map((a) => a.trim()).filter(Boolean),
      });
      setResult(res);
      onChanged?.();
      if (res.kept) {
        setContext("");
        setErrorText("");
        setResolution("");
        setAttempts([""]);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const fp = result?.kept ? result.memory.fingerprint : result?.fingerprint;
  const score = result?.kept ? result.memory.reusability : result?.reusability;

  return (
    <div className="inner narrow">
      <h1 className="screen">Capture a mistake</h1>
      <p className="sub">
        Record what broke and what fixed it. Deja Vu decides whether it is worth
        keeping — and tells you why either way.
      </p>

      {error && <div className="err">{error}</div>}

      <div className="field">
        <label className="label" htmlFor="ctx">What were you doing?</label>
        <textarea
          id="ctx"
          value={context}
          onChange={(e) => setContext(e.target.value)}
          placeholder="Scraper fanning out requests with asyncio.gather"
          style={{ minHeight: 64 }}
        />
      </div>

      <div className="field">
        <label className="label" htmlFor="err">The error</label>
        <textarea
          id="err"
          value={errorText}
          onChange={(e) => setErrorText(e.target.value)}
          spellCheck="false"
          placeholder="RuntimeError: Session is closed"
        />
      </div>

      <div className="field">
        <label className="label" htmlFor="fix">What actually fixed it</label>
        <textarea
          id="fix"
          value={resolution}
          onChange={(e) => setResolution(e.target.value)}
          placeholder="Moved the ClientSession context manager to wrap the gather call."
        />
      </div>

      <div className="field">
        <span className="label">What you tried that did not work</span>
        {attempts.map((a, i) => (
          <div className="attempts-row" key={i}>
            <input
              value={a}
              onChange={(e) => setAttempt(i, e.target.value)}
              placeholder={i === 0 ? "wrapped each task in try/except" : "another dead end"}
              aria-label={`Failed attempt ${i + 1}`}
            />
            <button
              className="mini"
              onClick={() =>
                setAttempts((list) =>
                  list.length === 1 ? [""] : list.filter((_, j) => j !== i)
                )
              }
              aria-label="Remove this attempt"
            >
              ×
            </button>
          </div>
        ))}
        <button
          className="mini"
          style={{ padding: "5px 12px", fontSize: 12 }}
          onClick={() => setAttempts((a) => [...a, ""])}
        >
          + add another
        </button>
      </div>

      <button className="primary" disabled={!canSave} onClick={save}>
        {busy ? <Spinner /> : "Remember this"}
      </button>

      {result && (
        <div className={"verdict " + (result.kept ? "kept" : "reject")}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "flex-start",
              gap: 20,
            }}
          >
            <div>
              <h3>{result.kept ? "Kept" : "Not worth remembering"}</h3>
              <p className="why">{result.reason}</p>
            </div>
            <div className={"score-big " + (result.kept ? "kept" : "reject")}>
              {score?.toFixed(2)}
            </div>
          </div>

          <Chips fingerprint={fp} />

          {fp && (
            <dl className="kv">
              <dt>root cause</dt>
              <dd>{fp.root_cause_category}</dd>
              <dt>trigger</dt>
              <dd>{fp.trigger_condition}</dd>
              <dt>generality</dt>
              <dd>{fp.generality}</dd>
              <dt>severity</dt>
              <dd>{fp.severity} / 5</dd>
            </dl>
          )}

          {result.consolidated?.length > 0 && (
            <p className="absorbed" style={{ marginTop: 14 }}>
              That made a pattern: “{result.consolidated[0].title}”
            </p>
          )}
        </div>
      )}
    </div>
  );
}
