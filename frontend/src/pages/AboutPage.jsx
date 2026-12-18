import React from "react";
import BentoCard from "../components/BentoCard";

const TECH_STACK = [
  {
    layer: "01 · Interface",
    stack: "React 18 + Vite",
    role: "Interactive Prompt Console, live Routing Inspector, Analytics table, and multi-page docs.",
  },
  {
    layer: "02 · Kernel",
    stack: "FastAPI Middleware",
    role: "Preprocessing, privacy screening, 5-signal complexity scoring, registry health checks, and arbitration.",
  },
  {
    layer: "03 · Local Tier",
    stack: "Ollama (phi3:mini · llama3.2:3b)",
    role: "Executes routine formatting, simple code, and privacy-locked prompts on-device at zero token cost.",
  },
  {
    layer: "04 · Cloud Tier",
    stack: "Groq · Gemini · OpenAI · Anthropic",
    role: "Handles multi-constraint system design, deep reasoning, and non-sensitive fallback escalation.",
  },
  {
    layer: "05 · Security",
    stack: "Regex + Presidio + spaCy",
    role: "Offline detection for emails, phones, API keys, passwords, Aadhaar/PAN IDs, people, and orgs.",
  },
  {
    layer: "06 · Ledger",
    stack: "PostgreSQL 16 + SQLite Fallback",
    role: "Persists anonymized SHA-256 hashes, feature vectors, latency, cost, savings, and user feedback.",
  },
];

export default function AboutPage({ onOpenDemo }) {
  return (
    <div className="bento-grid">
      <BentoCard spanClass="bento-span-7" disableTilt>
        <span className="card-kicker mono">Project Story</span>
        <h1 className="page-heading">Why model routing belongs in an OS layer.</h1>
        <p className="page-lead">
          Sending every user prompt—from a simple date format change to a distributed architecture
          spec—to one frontier cloud model wastes money, adds network latency, and leaks
          confidential text without oversight.
        </p>
        <p className="card-body">
          Polymorphic Intelligence treats models like system devices. Just as an operating system
          schedules processes based on permissions, memory, and workload, this kernel inspects data
          sensitivity and prompt complexity first, keeps routine or private work local, escalates
          hard reasoning safely, and explains every routing verdict.
        </p>
      </BentoCard>

      <BentoCard spanClass="bento-span-5" disableTilt>
        <span className="card-kicker mono">Local Setup</span>
        <h2 className="card-title">Single-port deployment</h2>
        <pre className="code-snippet mono">
{`ollama pull phi3:mini
uvicorn backend.main:app --reload --port 8000`}
        </pre>
        <p className="card-body">
          PostgreSQL runs via Docker (`polymorphic_db`), with automatic async SQLite fallback when
          Postgres is offline.
        </p>
        <button type="button" onClick={onOpenDemo} className="site-btn-primary full-width">
          Open Live Console
        </button>
      </BentoCard>

      {TECH_STACK.map((item) => (
        <BentoCard key={item.layer} spanClass="bento-span-4">
          <span className="card-kicker mono">{item.layer}</span>
          <h3 className="card-title">{item.stack}</h3>
          <p className="card-body">{item.role}</p>
        </BentoCard>
      ))}
    </div>
  );
}
