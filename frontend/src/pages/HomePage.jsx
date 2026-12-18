import React from "react";
import BentoCard from "../components/BentoCard";
import HeroKernel3D from "../components/HeroKernel3D";

const HIGHLIGHTS = [
  {
    index: "01 / Screen",
    title: "Sensitive data stays on your device",
    body: "Local regex, Microsoft Presidio, and spaCy NER catch names, keys, emails, and Indian IDs before any external network request—and lock fallback locally too.",
    stat: "0%",
    statLabel: "privacy leak (0 of 2 PII prompts)",
  },
  {
    index: "02 / Route",
    title: "Routine prompts cost zero tokens",
    body: "A 5-signal complexity score C is weighed against dynamic threshold theta. Simple formatting stays on local Ollama models; hard reasoning escalates cleanly.",
    stat: "57.2%",
    statLabel: "cost saved vs. always-cloud",
  },
  {
    index: "03 / Explain",
    title: "Verified outputs and honest handoffs",
    body: "Every reply shows the exact model, latency, and C vs. theta meter. Unsupported deliverables hand off to 80 cataloged tools with tailored prompts.",
    stat: "95.9%",
    statLabel: "quality parity (4.7/5 vs. 4.9/5)",
  },
];

const MINI_TRACE = [
  {
    prompt: "Convert 2026-12-15 to DD/MM/YYYY",
    signal: "C = 0.08 <= 0.55 · Clean",
    verdict: "Local · phi3:mini",
    tone: "local",
  },
  {
    prompt: "Review medical chart for Rahul Verma",
    signal: "Entity [PERSON] detected",
    verdict: "Locked On-Device",
    tone: "protected",
  },
  {
    prompt: "Architect a distributed rate limiter in Redis",
    signal: "C = 0.78 > 0.55 · Clean",
    verdict: "Cloud · gpt-oss-120b",
    tone: "cloud",
  },
];

export default function HomePage({ onNavigate, onOpenDemo }) {
  return (
    <div className="home-editorial">
      {/* Unboxed Hero Split */}
      <section className="hero-open-grid" aria-label="Introduction">
        <div className="hero-copy">
          <p className="hero-kicker mono">Polymorphic Intelligence · OS Routing Kernel</p>
          <h1 className="hero-display">
            Local when it can.
            <br />
            <span className="hero-display-muted">Cloud when it should.</span>
          </h1>
          <p className="hero-subtitle">
            Middleware that screens each prompt on-device for sensitive data, scores complexity,
            and routes between local Ollama SLMs and frontier cloud LLMs—explaining every verdict.
          </p>
          <div className="hero-cta-row">
            <button type="button" onClick={onOpenDemo} className="site-btn-primary">
              Open Live Console
            </button>
            <button
              type="button"
              onClick={() => onNavigate("features")}
              className="site-btn-secondary"
            >
              Read Architecture
            </button>
          </div>
        </div>

        <div className="hero-visual">
          <HeroKernel3D />
        </div>
      </section>

      {/* Bento Grid */}
      <div className="bento-grid">
        {/* Compact Kernel Trace Preview Strip */}
        <BentoCard spanClass="bento-span-12 trace-strip-card" disableTilt>
          <div className="trace-strip-head">
            <span className="mono trace-strip-title">KERNEL ROUTING TRACE PREVIEW</span>
            <button
              type="button"
              onClick={() => onNavigate("showcase")}
              className="inline-text-action"
            >
              View benchmark results &rarr;
            </button>
          </div>
          <div className="trace-rows">
            {MINI_TRACE.map((item) => (
              <div key={item.prompt} className="trace-row">
                <span className="trace-prompt">&ldquo;{item.prompt}&rdquo;</span>
                <span className="trace-signal mono">{item.signal}</span>
                <span className={`trace-verdict is-${item.tone}`}>{item.verdict}</span>
              </div>
            ))}
          </div>
        </BentoCard>

        {/* Three Highlights */}
        {HIGHLIGHTS.map((item) => (
          <BentoCard key={item.title} spanClass="bento-span-4 highlight-card">
            <span className="card-kicker mono">{item.index}</span>
            <h2 className="card-title">{item.title}</h2>
            <p className="card-body">{item.body}</p>
            <div className="card-stat-footer">
              <span className="card-stat-value mono">{item.stat}</span>
              <span className="card-stat-note">{item.statLabel}</span>
            </div>
          </BentoCard>
        ))}
      </div>
    </div>
  );
}
