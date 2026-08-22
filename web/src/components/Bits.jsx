// Small shared pieces: the confidence bar and the fingerprint chips.
// Both appear on every screen, so their meaning has to stay identical everywhere.

// Confidence is the one number the problem statement asks us to expose, so it gets
// a colour ramp rather than a flat fill: strong memories read warm, faded ones grey out.
export function ConfidenceBar({ value, label = "confidence" }) {
  const pct = Math.round(value * 100);
  const color =
    value >= 0.66 ? "var(--teal)" : value >= 0.33 ? "var(--accent)" : "var(--clay)";
  return (
    <div className="bar-wrap">
      <div
        className="bar"
        role="meter"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label}
      >
        <i style={{ width: `${Math.max(pct, 2)}%`, background: color }} />
      </div>
      <span className="bar-num">{value.toFixed(2)}</span>
    </div>
  );
}

// The fingerprint made visible. Root cause is highlighted because it is the field
// doing most of the structural matching.
export function Chips({ fingerprint, limit = 5 }) {
  if (!fingerprint) return null;
  const entities = (fingerprint.entities || []).slice(0, limit);
  return (
    <div className="chips">
      <span className="chip hot">{fingerprint.root_cause_category}</span>
      <span className="chip">{fingerprint.domain}</span>
      {entities.map((e) => (
        <span className="chip" key={e}>
          {e}
        </span>
      ))}
    </div>
  );
}

export function Spinner() {
  return <span className="spin" aria-label="working" />;
}

// Shown the instant a probe fires, before the response lands. Perceived speed
// matters more than actual speed when a judge is watching.
export function NudgeSkeleton() {
  return (
    <div className="skeleton" aria-hidden="true">
      <div className="line" style={{ width: "38%" }} />
      <div className="line" />
      <div className="line short" />
    </div>
  );
}
