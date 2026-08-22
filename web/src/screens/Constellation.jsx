import { useEffect, useMemo, useRef, useState } from "react";

// A live 3D map of everything Deja Vu is holding.
//
// This is not decoration — every visual property carries a value from the memory
// it draws, so the picture answers questions the list view cannot: which failure
// modes dominate, which memories are fading, and which incidents a pattern has
// pulled together.
//
//   position   memories orbit the cluster centre of their root-cause category,
//              so shared causes are physically adjacent regardless of language
//   size       reusability — what triage judged the lesson to be worth
//   brightness confidence — faded memories literally dim as they decay
//   colour     amber for raw incidents, teal for consolidated patterns
//   links      drawn between a pattern and the incidents it absorbed
//
// Rendered on a 2D canvas with a hand-rolled perspective projection rather than a
// 3D library: a few hundred nodes do not justify shipping a renderer, and this
// keeps the bundle at zero extra dependencies.

const FOV = 520;
const RADIUS = 220;

const COLORS = {
  raw: [228, 169, 74],      // --accent
  pattern: [76, 181, 166],  // --teal
  archived: [110, 122, 140],
};

function hashAngle(str) {
  let h = 0;
  for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) | 0;
  return (Math.abs(h) % 1000) / 1000;
}

// Deterministic layout: each root cause owns a point on the sphere, and its
// memories sit in a small halo around it. Same data always draws the same map.
function buildNodes(memories) {
  const causes = [...new Set(memories.map((m) => m.fingerprint?.root_cause_category || "other"))];
  const centres = {};
  causes.forEach((c, i) => {
    const golden = Math.PI * (3 - Math.sqrt(5));
    const y = 1 - (i / Math.max(causes.length - 1, 1)) * 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = golden * i;
    centres[c] = {
      x: Math.cos(theta) * r * RADIUS,
      y: y * RADIUS * 0.72,
      z: Math.sin(theta) * r * RADIUS,
    };
  });

  return memories.map((m) => {
    const cause = m.fingerprint?.root_cause_category || "other";
    const c = centres[cause];
    const a = hashAngle(m.id) * Math.PI * 2;
    const b = hashAngle(m.id + "b") * Math.PI;
    const spread = m.kind === "pattern" ? 0 : 52;
    return {
      mem: m,
      cause,
      x: c.x + Math.cos(a) * Math.sin(b) * spread,
      y: c.y + Math.cos(b) * spread,
      z: c.z + Math.sin(a) * Math.sin(b) * spread,
      r: (m.kind === "pattern" ? 9 : 4) + (m.reusability || 0.5) * 5,
    };
  });
}

export default function Constellation({ memories, onSelect }) {
  const canvasRef = useRef(null);
  const stateRef = useRef({ yaw: 0, pitch: -0.22, dragging: false, lx: 0, ly: 0, hover: null });
  const [selected, setSelected] = useState(null);
  const [reduced, setReduced] = useState(false);

  const nodes = useMemo(() => buildNodes(memories), [memories]);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(mq.matches);
    const on = () => setReduced(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    let raf;
    let t = 0;

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const rect = canvas.getBoundingClientRect();
      canvas.width = rect.width * dpr;
      canvas.height = rect.height * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    resize();
    window.addEventListener("resize", resize);

    function project(n, s) {
      const cy = Math.cos(s.yaw), sy = Math.sin(s.yaw);
      const cp = Math.cos(s.pitch), sp = Math.sin(s.pitch);
      let x = n.x * cy - n.z * sy;
      let z = n.x * sy + n.z * cy;
      let y = n.y * cp - z * sp;
      z = n.y * sp + z * cp;
      const scale = FOV / (FOV + z);
      const rect = canvas.getBoundingClientRect();
      return {
        sx: rect.width / 2 + x * scale,
        sy: rect.height / 2 + y * scale,
        scale,
        z,
      };
    }

    function draw() {
      const s = stateRef.current;
      const rect = canvas.getBoundingClientRect();
      if (!s.dragging && !reduced) s.yaw += 0.0022;
      t += 0.02;

      ctx.clearRect(0, 0, rect.width, rect.height);

      const drawn = nodes
        .map((n) => ({ n, p: project(n, s) }))
        .sort((a, b) => b.p.z - a.p.z);

      const byId = new Map(drawn.map((d) => [d.n.mem.id, d]));

      // links: a pattern to each incident it absorbed
      ctx.lineWidth = 1;
      for (const d of drawn) {
        const pid = d.n.mem.parent_id;
        if (!pid || !byId.has(pid)) continue;
        const parent = byId.get(pid);
        const alpha = 0.13 + 0.1 * Math.sin(t + d.p.sx * 0.01);
        ctx.strokeStyle = `rgba(76,181,166,${alpha})`;
        ctx.beginPath();
        ctx.moveTo(d.p.sx, d.p.sy);
        ctx.lineTo(parent.p.sx, parent.p.sy);
        ctx.stroke();
      }

      for (const { n, p } of drawn) {
        const m = n.mem;
        const conf = m.confidence ?? 1;
        const key = m.archived ? "archived" : m.kind === "pattern" ? "pattern" : "raw";
        const [r, g, b] = COLORS[key];
        const depth = Math.max(0.25, Math.min(1, p.scale));
        const alpha = (0.28 + conf * 0.72) * depth;
        const radius = Math.max(1.5, n.r * p.scale);
        const isHover = s.hover === m.id;
        const isSel = selected === m.id;

        // glow
        const glow = ctx.createRadialGradient(p.sx, p.sy, 0, p.sx, p.sy, radius * 4.5);
        glow.addColorStop(0, `rgba(${r},${g},${b},${alpha * 0.5})`);
        glow.addColorStop(1, `rgba(${r},${g},${b},0)`);
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, radius * 4.5, 0, Math.PI * 2);
        ctx.fill();

        // pattern nodes breathe, so the consolidated lessons read as alive
        const pulse =
          m.kind === "pattern" && !reduced ? 1 + Math.sin(t * 1.6) * 0.09 : 1;

        ctx.fillStyle = `rgba(${r},${g},${b},${Math.min(1, alpha + 0.18)})`;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, radius * pulse, 0, Math.PI * 2);
        ctx.fill();

        if (isHover || isSel) {
          ctx.strokeStyle = `rgba(${r},${g},${b},0.9)`;
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.arc(p.sx, p.sy, radius * pulse + 6, 0, Math.PI * 2);
          ctx.stroke();

          ctx.font = "12px ui-monospace, Consolas, monospace";
          ctx.fillStyle = "rgba(228,232,238,0.95)";
          ctx.textAlign = "center";
          const label = m.title.length > 44 ? m.title.slice(0, 42) + "…" : m.title;
          ctx.fillText(label, p.sx, p.sy - radius - 14);
        }

        p.radius = radius;
      }

      stateRef.current.projected = drawn;
      raf = requestAnimationFrame(draw);
    }

    draw();
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, [nodes, reduced, selected]);

  function pick(e) {
    const canvas = canvasRef.current;
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const drawn = stateRef.current.projected || [];
    let best = null;
    let bestD = 22;
    for (const d of drawn) {
      const dist = Math.hypot(d.p.sx - mx, d.p.sy - my);
      if (dist < bestD) {
        bestD = dist;
        best = d.n.mem;
      }
    }
    return best;
  }

  const chosen = memories.find((m) => m.id === selected);

  return (
    <div className="inner">
      <h1 className="screen">Memory map</h1>
      <p className="sub">
        Every memory Deja Vu holds, arranged by the shape of the problem rather than by
        date. Memories orbit the cluster of their root cause, so the same failure mode
        sits together across languages. Drag to turn it; click a node to read it.
      </p>

      <div className="galaxy-wrap">
        <canvas
          ref={canvasRef}
          className="galaxy"
          onMouseDown={(e) => {
            const s = stateRef.current;
            s.dragging = true;
            s.lx = e.clientX;
            s.ly = e.clientY;
          }}
          onMouseUp={() => (stateRef.current.dragging = false)}
          onMouseLeave={() => {
            stateRef.current.dragging = false;
            stateRef.current.hover = null;
          }}
          onMouseMove={(e) => {
            const s = stateRef.current;
            if (s.dragging) {
              s.yaw += (e.clientX - s.lx) * 0.006;
              s.pitch = Math.max(-1.2, Math.min(1.2, s.pitch + (e.clientY - s.ly) * 0.004));
              s.lx = e.clientX;
              s.ly = e.clientY;
            } else {
              const hit = pick(e);
              s.hover = hit ? hit.id : null;
              e.currentTarget.style.cursor = hit ? "pointer" : "grab";
            }
          }}
          onClick={(e) => {
            const hit = pick(e);
            if (hit) {
              setSelected(hit.id);
              onSelect?.(hit);
            }
          }}
        />

        <div className="galaxy-legend">
          <span><i className="key raw" /> incident</span>
          <span><i className="key pattern" /> consolidated pattern</span>
          <span><i className="key faded" /> faded / archived</span>
          <span className="legend-note">size = reusability · brightness = confidence</span>
        </div>

        {chosen && (
          <div className="galaxy-card">
            <span className="nudge-kind">
              {chosen.kind === "pattern" ? "Pattern" : chosen.fingerprint?.root_cause_category}
            </span>
            <h3 className="nudge-title">{chosen.title}</h3>
            <div className="bar-wrap">
              <div className="bar">
                <i
                  style={{
                    width: `${Math.max(chosen.confidence * 100, 2)}%`,
                    background:
                      chosen.confidence >= 0.66
                        ? "var(--teal)"
                        : chosen.confidence >= 0.33
                        ? "var(--accent)"
                        : "var(--clay)",
                  }}
                />
              </div>
              <span className="bar-num">{chosen.confidence.toFixed(2)}</span>
            </div>
            {chosen.resolution && <div className="nudge-fix">{chosen.resolution}</div>}
            <button className="act" onClick={() => setSelected(null)}>
              close
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
