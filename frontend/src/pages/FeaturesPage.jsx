import React from "react";
import BentoCard from "../components/BentoCard";

const STAGES = [
  {
    num: "01",
    name: "Screen",
    span: "bento-span-6",
    spec: "Regex + Microsoft Presidio + spaCy en_core_web_sm",
    summary:
      "Runs offline before any network call. Flags emails, phone numbers, API keys, passwords, Aadhaar/PAN IDs, plus unlabeled person names, locations, and organizations.",
    note: "Guarantee: flagged prompts stay local—including during fallback.",
  },
  {
    num: "02",
    name: "Score",
    span: "bento-span-6",
    spec: "C = 0.20L + 0.25R + 0.20K + 0.20S + 0.15D",
    summary:
      "Normalizes text against the 8,192-token limit and combines token length, reasoning verbs, code/math syntax, constraints, and technical domain density into C in [0, 1].",
    note: "Short prompts asking for heavy end-to-end deliverables escalate automatically.",
  },
  {
    num: "03",
    name: "Route",
    span: "bento-span-4",
    spec: "C <= theta_route + hardware load",
    summary:
      "Checks live Ollama tags and psutil CPU/RAM metrics, then arbitrates Local vs. Cloud with Thompson Sampling posteriors in the borderline band.",
    note: "Manual overrides and Strict Privacy stay honored.",
  },
  {
    num: "04",
    name: "Verify",
    span: "bento-span-4",
    spec: "Schema, code fence & AST checks",
    summary:
      "Validates non-empty replies and structured output. Safe failures escalate to Cloud; sensitive failures retry on llama3.2:3b without external calls.",
    note: "Non-chat tasks hand off to 80 vetted tools with Copy Tailored Prompt.",
  },
  {
    num: "05",
    name: "Learn",
    span: "bento-span-4",
    spec: "SHA-256 logs + Beta calibration",
    summary:
      "Thumbs feedback recalibrates theta_route and Beta(alpha, beta) arms per complexity bucket, while suggestion ratings re-rank tools after 10 votes.",
    note: "Raw prompt strings are never stored in the database.",
  },
];

export default function FeaturesPage({ onOpenDemo }) {
  return (
    <div className="bento-grid">
      <BentoCard spanClass="bento-span-12" disableTilt>
        <div className="section-banner">
          <div>
            <span className="card-kicker mono">Kernel Pipeline</span>
            <h1 className="page-heading">Five deterministic &amp; adaptive stages</h1>
            <p className="page-lead">
              Screen, Score, Route, Verify, and Learn execute sequentially for every prompt and
              stream telemetry directly into the Routing Inspector.
            </p>
          </div>
          <button type="button" onClick={onOpenDemo} className="site-btn-primary">
            Inspect Live Pipeline
          </button>
        </div>
      </BentoCard>

      {STAGES.map((stage) => (
        <BentoCard key={stage.name} spanClass={stage.span}>
          <div className="stage-header">
            <span className="stage-index mono">{stage.num}</span>
            <h2 className="stage-title">{stage.name}</h2>
          </div>
          <div className="stage-spec mono">{stage.spec}</div>
          <p className="card-body">{stage.summary}</p>
          <p className="stage-footnote">{stage.note}</p>
        </BentoCard>
      ))}
    </div>
  );
}
