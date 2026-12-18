import React from "react";
import BentoCard from "../components/BentoCard";

const EARLY_METRICS = [
  {
    label: "Privacy Leak Rate",
    value: "0%",
    detail: "0 of 2 PII prompts reached a cloud model in the 10-prompt live run.",
  },
  {
    label: "Cost Saved vs. Cloud",
    value: "57.2%",
    detail: "Measured across the stratified 10-prompt live evaluation.",
  },
  {
    label: "Quality Parity",
    value: "95.9%",
    detail: "4.7 / 5 vs. 4.9 / 5 always-cloud score in the 10-prompt live run.",
  },
  {
    label: "Fallback Catalog",
    value: "80",
    detail: "Specialized tools across 11 subjects and 13 task domains.",
  },
];

const ROUTING_EXAMPLES = [
  {
    prompt: "Convert 2026-12-15 to DD/MM/YYYY and MM/DD/YYYY formats.",
    trace: "C = 0.08 <= 0.55 · PII: Clean",
    route: "Local · phi3:mini",
    tone: "local",
    explanation: "Routine formatting resolves locally on Ollama weights with ₹0 token spend.",
  },
  {
    prompt: "Review medical chart for Rahul Verma and summarize follow-up steps.",
    trace: "Entity: [PERSON] · Privacy Lock Active",
    route: "Locked On-Device",
    tone: "protected",
    explanation:
      "Unlabeled name detected offline by Presidio/spaCy. Cloud calls and external handoffs stay blocked.",
  },
  {
    prompt:
      "Design a fault-tolerant distributed rate limiter using Redis and analyze consistency trade-offs.",
    trace: "C = 0.78 > 0.55 · PII: Clean",
    route: "Cloud · Escalated",
    tone: "cloud",
    explanation:
      "Clean privacy audit combined with multi-constraint architectural reasoning escalates to cloud.",
  },
  {
    prompt: "Generate a full ppt on EV battery trends",
    trace: "Task: FILE_OUTPUT (presentation)",
    route: "Handoff · Gamma",
    tone: "handoff",
    explanation:
      "Recognizes standalone deck generation outside chat and provides Gamma with a structured Copy Prompt.",
  },
];

export default function ShowcasePage({ onOpenDemo }) {
  return (
    <div className="bento-grid">
      <BentoCard spanClass="bento-span-12" disableTilt>
        <div className="section-banner">
          <div>
            <span className="card-kicker mono">Evaluation &amp; Traces</span>
            <h1 className="page-heading">Routing examples &amp; 10-prompt live run</h1>
            <p className="page-lead">
              Early measurements from live Ollama and cloud execution. The full 200-prompt
              benchmark is pending.
            </p>
          </div>
          <span className="pending-pill mono">Status: 200-prompt benchmark pending</span>
        </div>
      </BentoCard>

      {EARLY_METRICS.map((metric) => (
        <BentoCard key={metric.label} spanClass="bento-span-3">
          <span className="card-kicker mono">{metric.label}</span>
          <div className="metric-hero-value mono">{metric.value}</div>
          <p className="card-body">{metric.detail}</p>
        </BentoCard>
      ))}

      {ROUTING_EXAMPLES.map((ex) => (
        <BentoCard key={ex.prompt} spanClass="bento-span-6 example-card">
          <div className="example-meta-row">
            <span className="trace-signal mono">{ex.trace}</span>
            <span className={`trace-verdict is-${ex.tone}`}>{ex.route}</span>
          </div>
          <blockquote className="example-quote">&ldquo;{ex.prompt}&rdquo;</blockquote>
          <p className="card-body">{ex.explanation}</p>
        </BentoCard>
      ))}

      <BentoCard spanClass="bento-span-12" disableTilt>
        <div className="section-banner">
          <div>
            <h2 className="card-title">Run these prompts yourself</h2>
            <p className="card-body">
              Switch to the interactive Console to inspect live C vs. theta meters, token counts,
              and PostgreSQL / SQLite telemetry.
            </p>
          </div>
          <button type="button" onClick={onOpenDemo} className="site-btn-primary">
            Open Live Console
          </button>
        </div>
      </BentoCard>
    </div>
  );
}
