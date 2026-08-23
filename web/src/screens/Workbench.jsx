import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import Nudge from "../components/Nudge.jsx";
import { NudgeSkeleton } from "../components/Bits.jsx";

const DEBOUNCE_MS = 700;
const MIN_CHARS = 24;

// Starting points for someone who has not hit a bug in the last five minutes.
// These are ordinary inputs, not shortcuts: clicking one fills the box and the
// same debounced probe runs that would run if you had typed it. Each is worded
// so it shares almost nothing with the memory it should find — which is the
// whole point, and easy to check by reading both.
const EXAMPLES = [
  {
    label: "A promise that outlived its socket",
    hint: "JavaScript — should reach a pattern learned from Python and Go",
    text:
      "Unhandled rejection: write after end. Promise.all settled but the socket " +
      "had already been torn down by the timeout handler.",
  },
  {
    label: "Mapping over something that isn't there",
    hint: "TypeScript",
    text:
      "React blew up with 'undefined is not an object' when the list came back " +
      "empty from the API.",
  },
  {
    label: "A spreadsheet that won't decode",
    hint: "Python",
    text:
      "Reading a spreadsheet export and python throws a decode error on the very " +
      "first character.",
  },
  {
    label: "Something it has never seen",
    hint: "should stay quiet — a memory that answers everything is not judging anything",
    text:
      "My Docker build takes eleven minutes because every layer reinvalidates.",
  },
];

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
                  read as{" "}
                  <b style={{ color: "var(--accent)" }}>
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

          <div className="examples">
            <span className="label" style={{ marginBottom: 9 }}>
              Nothing broken right now? Borrow one of these
            </span>
            {EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                className="example"
                onClick={() => setText(ex.text)}
                title={ex.text}
              >
                <span className="example-label">{ex.label}</span>
                <span className="example-hint">{ex.hint}</span>
              </button>
            ))}
            <p className="examples-note">
              These fill the box above and nothing else — the same extraction and the
              same scoring run as on anything you type yourself.
            </p>
          </div>
        </div>

        <aside className="rail" aria-live="polite">
          {probing && hits.length === 0 && <NudgeSkeleton />}

          {!probing && hits.map((h) => <Nudge key={h.id} hit={h} onFeedback={onChanged} />)}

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
