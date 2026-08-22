import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import Nudge from "../components/Nudge.jsx";
import { NudgeSkeleton } from "../components/Bits.jsx";

const DEBOUNCE_MS = 700;
const MIN_CHARS = 24;

// The default screen, and deliberately the one without a search button.
// You paste a problem; the probe fires on its own and the memory comes to you.
export default function Workbench({ onChanged }) {
  const [text, setText] = useState("");
  const [hits, setHits] = useState([]);
  const [fingerprint, setFingerprint] = useState(null);
  const [threshold, setThreshold] = useState(null);
  const [probing, setProbing] = useState(false);
  const [error, setError] = useState("");
  const [touched, setTouched] = useState(false);

  const timer = useRef(null);
  const latest = useRef(0);

  useEffect(() => {
    clearTimeout(timer.current);

    if (text.trim().length < MIN_CHARS) {
      setHits([]);
      setFingerprint(null);
      setProbing(false);
      return;
    }

    setProbing(true);
    timer.current = setTimeout(async () => {
      const token = ++latest.current;
      try {
        const res = await api.probe(text.trim());
        // A slower earlier request must never overwrite a newer result.
        if (token !== latest.current) return;
        setHits(res.hits || []);
        setFingerprint(res.fingerprint);
        setThreshold(res.threshold);
        setError("");
        setTouched(true);
      } catch (e) {
        if (token === latest.current) setError(e.message);
      } finally {
        if (token === latest.current) setProbing(false);
      }
    }, DEBOUNCE_MS);

    return () => clearTimeout(timer.current);
  }, [text]);

  return (
    <div className="inner">
      <h1 className="screen">Workbench</h1>
      <p className="sub">
        Paste an error or describe what you are stuck on. Nothing to click — if you have
        solved something like it before, it will come to you.
      </p>

      {error && <div className="err">{error}</div>}

      <div className="wb">
        <div>
          <label className="label" htmlFor="probe">
            What are you hitting?
          </label>
          <textarea
            id="probe"
            className="probe"
            value={text}
            onChange={(e) => setText(e.target.value)}
            spellCheck="false"
            placeholder={
              "TypeError: Cannot read properties of undefined (reading 'map')\n\n" +
              "…or just describe it in your own words."
            }
          />
          <div className="probe-meta">
            {probing && (
              <span>
                <span className="spin" /> &nbsp;reading the shape of it…
              </span>
            )}
            {!probing && fingerprint && (
              <>
                <span>
                  read as <b style={{ color: "var(--accent)" }}>
                    {fingerprint.root_cause_category}
                  </b>{" "}
                  in {fingerprint.domain}
                </span>
                {threshold != null && <span>surfacing above {threshold.toFixed(2)}</span>}
              </>
            )}
            {!probing && !fingerprint && text.trim().length > 0 && (
              <span>keep going — {MIN_CHARS - text.trim().length} more characters</span>
            )}
          </div>
        </div>

        <aside className="rail" aria-live="polite">
          {probing && hits.length === 0 && <NudgeSkeleton />}

          {!probing &&
            hits.map((h) => (
              <Nudge key={h.id} hit={h} onFeedback={onChanged} />
            ))}

          {!probing && hits.length === 0 && (
            <div className="rail-empty">
              {touched
                ? "Nothing in memory matches this closely enough to interrupt you."
                : "Memories surface here on their own."}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
