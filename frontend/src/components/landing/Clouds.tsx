/** Soft drifting clouds for the hero sky. Pure SVG: overlapping puffs pushed
 * through a turbulence displacement + blur so the edges look wispy rather
 * than cartoon-round. Each cloud drifts slowly with a CSS transform only
 * (the filter is rasterised once), so it stays cheap. */

const PUFFS: [number, number, number][] = [
  [70, 112, 42], [118, 86, 56], [182, 70, 66], [250, 82, 58], [308, 104, 44], [150, 118, 60], [232, 118, 62],
];

function Cloud({ id, tone = "#ffffff", shade = "#d9e3f1" }: { id: string; tone?: string; shade?: string }) {
  return (
    <svg viewBox="0 0 380 170" aria-hidden>
      <defs>
        <filter id={id} x="-20%" y="-30%" width="140%" height="160%">
          <feTurbulence type="fractalNoise" baseFrequency="0.012" numOctaves="4" seed={id.length * 7} />
          <feDisplacementMap in="SourceGraphic" scale="34" />
          <feGaussianBlur stdDeviation="5" />
        </filter>
      </defs>
      <g filter={`url(#${id})`}>
        {/* underside shadow first, then the bright body slightly higher */}
        <ellipse cx="190" cy="132" rx="150" ry="22" fill={shade} opacity="0.85" />
        {PUFFS.map(([cx, cy, r], i) => (
          <circle key={i} cx={cx} cy={cy + 6} r={r} fill={shade} opacity="0.9" />
        ))}
        {PUFFS.map(([cx, cy, r], i) => (
          <circle key={`b${i}`} cx={cx} cy={cy - 2} r={r * 0.94} fill={tone} />
        ))}
      </g>
    </svg>
  );
}

const CLOUDS = [
  { left: "-8%", top: "14%", w: "26rem", t: "70s", cls: "drift", opacity: 0.9 },
  { left: "58%", top: "6%", w: "20rem", t: "85s", cls: "drift-rev", opacity: 0.7 },
  { left: "78%", top: "38%", w: "30rem", t: "65s", cls: "drift", opacity: 0.85 },
  { left: "28%", top: "58%", w: "22rem", t: "90s", cls: "drift-rev", opacity: 0.55 },
];

export default function Clouds() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
      {CLOUDS.map((c, i) => (
        <div key={i} className={`fin-cloud ${c.cls}`} style={{ left: c.left, top: c.top, width: c.w, opacity: c.opacity, "--t": c.t } as React.CSSProperties}>
          <Cloud id={`fin-cloud-${i}`} />
        </div>
      ))}
      {/* low cloud bank the page rises out of */}
      <div className="absolute inset-x-0 bottom-0 h-[38%]">
        {[-6, 18, 42, 66, 88].map((x, i) => (
          <div key={x} className={`fin-cloud ${i % 2 ? "drift-rev" : "drift"}`} style={{ left: `${x - 8}%`, bottom: `${-34 + (i % 2) * 8}%`, width: "34rem", "--t": `${60 + i * 9}s` } as React.CSSProperties}>
            <Cloud id={`fin-bank-${i}`} tone="#fdfbf7" shade="#e6e8ef" />
          </div>
        ))}
        <div className="absolute inset-x-0 bottom-0 h-1/2 bg-gradient-to-b from-transparent to-[var(--fin-bg)]" />
      </div>
    </div>
  );
}
