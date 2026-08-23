// The animation below is the product's core claim made literal: a new incident
// ("now") recalls a structurally-matching one from the past ("then") even though
// the wording barely overlaps. Everything is CSS/SMIL-driven and loops on its
// own — there's nothing to wire up, and it degrades to a static diagram under
// prefers-reduced-motion.
export default function Home({ onNavigate }) {
  return (
    <div className="inner home">
      <section className="hero">
        <p className="eyebrow">Deja Vu</p>
        <h1 className="hero-title">
          You&rsquo;ve been here before.
          <br />
          Now it tells you.
        </h1>
        <p className="hero-sub">
          A memory layer for the mistakes you&rsquo;ve already solved. Deja Vu fingerprints the{" "}
          <i>structure</i> of a bug, not its wording, so the fix surfaces the moment you hit
          something with the same shape &mdash; even in a different language.
        </p>
        <div className="hero-actions">
          <button className="primary" onClick={() => onNavigate("workbench")}>
            Open the workbench
          </button>
          <button className="ghost" onClick={() => onNavigate("capture")}>
            Capture a mistake
          </button>
        </div>
      </section>

      <section className="recall-demo" aria-hidden="true">
        <div className="recall-card then">
          <span className="recall-tag">3 weeks ago</span>
          <h4>aiohttp session closed mid-request</h4>
          <p>async-lifecycle &middot; python</p>
        </div>

        <div className="recall-arc-wrap">
          <svg className="recall-arc" viewBox="0 0 320 140" preserveAspectRatio="none">
            <path
              id="recallpath"
              d="M 280 30 C 210 130, 110 130, 40 30"
              fill="none"
            />
            <circle className="pulse-dot" r="4.5">
              <animateMotion dur="2.6s" repeatCount="indefinite">
                <mpath href="#recallpath" />
              </animateMotion>
            </circle>
          </svg>
          <span className="recall-match">same root cause</span>
        </div>

        <div className="recall-card now">
          <span className="recall-tag hot">right now</span>
          <h4>Promise.all rejects, socket left open</h4>
          <p>async-lifecycle &middot; javascript</p>
        </div>
      </section>

      <section className="pillars">
        <div className="pillar">
          <span className="label">Structure, not wording</span>
          <p>
            A cosine-similarity search misses this pair entirely &mdash; they share almost no
            text. Deja Vu matches on root cause, entities and domain instead.
          </p>
        </div>
        <div className="pillar">
          <span className="label">Confidence decay</span>
          <p>
            Memories fade on a 30-day half-life and strengthen when confirmed, so stale advice
            quietens instead of going stale-silent.
          </p>
        </div>
        <div className="pillar">
          <span className="label">Ambient surfacing</span>
          <p>
            No search box. A debounced probe fires as you type in the workbench, and the nudge
            comes to you.
          </p>
        </div>
      </section>
    </div>
  );
}
