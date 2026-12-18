import React, { useEffect, useRef, useState } from "react";

function toPct(value) {
  const num = Number(value);
  if (Number.isNaN(num)) return 0;
  const pct = num <= 1 ? num * 100 : num;
  return Math.max(0, Math.min(100, Math.round(pct)));
}

const ROUTE_LABEL = {
  local: "Ran on your device",
  sensitive: "Stayed local: sensitive data",
  cloud: "Sent to the cloud",
};

/**
 * Reusable flat Editorial Brutalism complexity vs. cutoff gauge.
 * Props:
 *   - complexity: number in [0, 1] or [0, 100]
 *   - cutoff: number in [0, 1] or [0, 100] (default 54)
 *   - route: optional "local" | "sensitive" | "cloud"
 *   - decision: optional plain-English route text for screen readers
 */
export default function VerdictMeter({
  complexity,
  cutoff = 54,
  route,
  decision,
}) {
  const cPct = toPct(complexity);
  const cutoffPct = toPct(cutoff);
  const resolvedRoute =
    route || (cPct <= cutoffPct ? "local" : "cloud");
  const decisionText =
    decision || ROUTE_LABEL[resolvedRoute] || "Routing decision";

  const rootRef = useRef(null);
  const [revealed, setRevealed] = useState(() => {
    if (typeof window === "undefined") return true;
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    return reduced || typeof IntersectionObserver === "undefined";
  });

  useEffect(() => {
    if (revealed || !rootRef.current) return undefined;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setRevealed(true);
          observer.disconnect();
        }
      },
      { threshold: 0.15 }
    );

    observer.observe(rootRef.current);
    return () => observer.disconnect();
  }, [revealed]);

  return (
    <div ref={rootRef} className="eb-gauge">
      <div
        className="eb-gauge-track"
        role="img"
        aria-label={`Complexity ${cPct}%, cutoff ${cutoffPct}%, decision: ${decisionText}`}
      >
        <div
          className="eb-gauge-cutoff"
          style={{ left: `${cutoffPct}%` }}
          aria-hidden="true"
        />
        <div
          className={`eb-gauge-marker is-${resolvedRoute}`}
          style={{ left: `${revealed ? cPct : 0}%` }}
          aria-hidden="true"
        />
      </div>
      <div className="eb-gauge-readout eb-mono">
        COMPLEXITY {cPct}% &middot; CUTOFF {cutoffPct}%
      </div>
    </div>
  );
}
