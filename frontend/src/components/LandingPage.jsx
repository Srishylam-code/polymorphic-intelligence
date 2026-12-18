import React from "react";
import VerdictMeter from "./VerdictMeter";

const EXAMPLE_VERDICTS = [
  {
    prompt: "Convert 12/03/2026 to an ISO date",
    reason: "Simple formatting task stays fast and free locally.",
    complexity: 9,
    cutoff: 54,
    route: "local",
    destination: "Ran on your device",
  },
  {
    prompt: "Review the medical chart for Rahul Verma",
    reason: "Complex, but a name was detected, so it never leaves the machine.",
    complexity: 62,
    cutoff: 54,
    route: "sensitive",
    destination: "Stayed local: sensitive data",
  },
  {
    prompt: "Design a distributed rate limiter",
    reason: "Multi-constraint architecture reasoning escalates to cloud.",
    complexity: 73,
    cutoff: 54,
    route: "cloud",
    destination: "Sent to the cloud",
  },
];

const PIPELINE_STAGES = [
  {
    fig: "FIG. 01",
    name: "Screen",
    body: "Scan locally with regex, Microsoft Presidio, and spaCy for names, keys, and Indian IDs.",
    spec: "TOOLS: REGEX · PRESIDIO · SPACY",
  },
  {
    fig: "FIG. 02",
    name: "Score",
    body: "Combine token length, reasoning cues, code or math, constraints, and domain terms into C.",
    spec: "SIGNAL: L · R · K · S · D → C",
  },
  {
    fig: "FIG. 03",
    name: "Route",
    body: "Keep sensitive or low-complexity prompts on your device; send harder clean prompts to the cloud.",
    spec: "POLICY: PII OR C <= θ → LOCAL",
  },
  {
    fig: "FIG. 04",
    name: "Verify",
    body: "Check output structure; escalate safe failures to the cloud and retry sensitive failures locally.",
    spec: "GUARD: JSON · AST · SAFE RETRY",
  },
  {
    fig: "FIG. 05",
    name: "Learn",
    body: "Use answer ratings and tool feedback to calibrate the cutoff and re-rank suggestions.",
    spec: "UPDATE: θ_ROUTE · BETA POSTERIOR",
  },
];

const TRUST_CELLS = [
  {
    index: "T/01",
    title: "Privacy by architecture",
    body: "Sensitive prompts are locked on-device before any network call, including during fallback.",
  },
  {
    index: "T/02",
    title: "Lower cost",
    body: "Everyday formatting and simple coding run on local Ollama weights at zero token cost.",
  },
  {
    index: "T/03",
    title: "Explained decisions",
    body: "Every answer shows the model chosen, the complexity score against the cutoff, and the reason.",
  },
  {
    index: "T/04",
    title: "Honest handoffs",
    body: "Tasks outside chat—slides, spreadsheets, or images—hand off to specialized tools unless data is private.",
  },
];

const EARLY_RESULTS = [
  {
    value: "0%",
    label: "Privacy leak rate",
    caption: "0 of 2 PII prompts left the device in the 10-prompt run",
    preliminary: true,
  },
  {
    value: "57.2%",
    label: "Cost saved vs. always-cloud",
    caption: "Measured on the 10-prompt stratified live run",
    preliminary: true,
  },
  {
    value: "95.9%",
    label: "Answer quality parity",
    caption: "4.7 / 5 vs. 4.9 / 5 always-cloud in the 10-prompt run",
    preliminary: true,
  },
  {
    value: "80",
    label: "Cataloged fallback tools",
    caption: "Verified Dec 2026 across 11 subjects and 13 domains",
    preliminary: false,
  },
];

export default function LandingPage({ onOpenDemo }) {
  return (
    <div className="eb-shell">
      <a href="#top" className="eb-skip-link eb-mono">
        Skip to main content
      </a>

      {/* 1. Navigation */}
      <header className="eb-nav">
        <div className="eb-container eb-nav-inner">
          <a href="#top" className="eb-wordmark">
            POLYMORPHIC INTELLIGENCE
          </a>

          <nav className="eb-nav-links" aria-label="Primary navigation">
            <a href="#how" className="eb-nav-link">
              How it works
            </a>
            <a href="#results" className="eb-nav-link">
              Results
            </a>
            <button
              type="button"
              onClick={onOpenDemo}
              className="eb-btn-primary eb-nav-cta"
            >
              <span>Try the demo</span>
              <span aria-hidden="true">&rarr;</span>
            </button>
          </nav>
        </div>
      </header>

      <main id="top">
        {/* 2. Hero */}
        <section className="eb-hero" aria-label="Overview">
          <div className="eb-container">
            <div className="eb-hero-strip eb-mono">
              PRIVACY-FIRST PROMPT ROUTING / FINAL-YEAR PROJECT / 2026
            </div>

            <h1 className="eb-hero-title">
              <span className="eb-hero-line">
                <span className="eb-hero-key">Local</span> when it can
                <span className="eb-hero-dot">.</span>
              </span>
              <span className="eb-hero-line">
                <span className="eb-hero-key">Cloud</span> when it should
                <span className="eb-hero-dot">.</span>
              </span>
            </h1>

            <div className="eb-hero-row">
              <div className="eb-hero-col-left">
                <p className="eb-body">
                  Each prompt is screened locally for sensitive data, scored for
                  complexity, and routed to an on-device model or a cloud LLM with
                  every decision explained.
                </p>
              </div>
              <div className="eb-hero-col-right">
                <div className="eb-hero-actions">
                  <button
                    type="button"
                    onClick={onOpenDemo}
                    className="eb-btn-primary"
                  >
                    Open the demo
                  </button>
                  <a href="#code" className="eb-btn-secondary">
                    View the code
                  </a>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 3. Decision Ledger (Three Example Prompts) */}
        <section className="eb-section" aria-labelledby="ledger-heading">
          <div className="eb-container">
            <span className="eb-section-label">§ 01 / DECISION LEDGER</span>
            <h2 id="ledger-heading" className="eb-section-heading">
              Routing decisions in practice
            </h2>

            <div className="eb-ledger" role="table" aria-label="Example routing decisions">
              <div className="eb-ledger-head" role="row">
                <div className="eb-ledger-cell eb-mono" role="columnheader">
                  01 / Prompt
                </div>
                <div className="eb-ledger-cell eb-mono" role="columnheader">
                  02 / Reason
                </div>
                <div className="eb-ledger-cell eb-mono" role="columnheader">
                  03 / Complexity vs Cutoff
                </div>
                <div className="eb-ledger-cell eb-mono" role="columnheader">
                  04 / Destination
                </div>
              </div>

              {EXAMPLE_VERDICTS.map((row) => (
                <div key={row.prompt} className="eb-ledger-row" role="row">
                  <div className="eb-ledger-cell eb-ledger-prompt" role="cell">
                    &ldquo;{row.prompt}&rdquo;
                  </div>
                  <div className="eb-ledger-cell eb-ledger-reason" role="cell">
                    {row.reason}
                  </div>
                  <div className="eb-ledger-cell eb-ledger-gauge" role="cell">
                    <VerdictMeter
                      complexity={row.complexity}
                      cutoff={row.cutoff}
                      route={row.route}
                      decision={row.destination}
                    />
                  </div>
                  <div className="eb-ledger-cell eb-ledger-dest" role="cell">
                    <span className={`eb-route-tag is-${row.route}`}>
                      {row.destination}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 4. How a Prompt Travels (Five-Column Technical Manual) */}
        <section id="how" className="eb-section" aria-labelledby="pipeline-heading">
          <div className="eb-container">
            <span className="eb-section-label">§ 02 / PIPELINE</span>
            <h2 id="pipeline-heading" className="eb-section-heading">
              How a prompt travels
            </h2>
            <p className="eb-body eb-section-subtitle">
              Five sequential stages run in middleware before and after model inference.
            </p>

            <ol className="eb-stages-grid">
              {PIPELINE_STAGES.map((stage, idx) => (
                <li key={stage.fig} className="eb-stage-cell">
                  <div className="eb-stage-top">
                    <span className="eb-stage-fig eb-mono">{stage.fig}</span>
                    <span className="eb-stage-arrow eb-mono" aria-hidden="true">
                      {idx < PIPELINE_STAGES.length - 1 ? "→" : "END"}
                    </span>
                  </div>
                  <h3 className="eb-stage-name">{stage.name}</h3>
                  <p className="eb-stage-body">{stage.body}</p>
                  <div className="eb-stage-spec eb-mono">{stage.spec}</div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* 5. Built to be trusted */}
        <section className="eb-section" aria-labelledby="trust-heading">
          <div className="eb-container">
            <span className="eb-section-label">§ 03 / PRINCIPLES</span>
            <h2 id="trust-heading" className="eb-section-heading">
              Built to be trusted
            </h2>

            <div className="eb-trust-grid">
              {TRUST_CELLS.map((cell) => (
                <article key={cell.index} className="eb-trust-cell">
                  <div className="eb-trust-index eb-mono">{cell.index}</div>
                  <h3 className="eb-trust-title">{cell.title}</h3>
                  <p className="eb-trust-body">{cell.body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* 6. Early results */}
        <section
          id="results"
          className="eb-section"
          aria-labelledby="results-heading"
        >
          <div className="eb-container">
            <span className="eb-section-label">§ 04 / EARLY RESULTS</span>
            <h2 id="results-heading" className="eb-section-heading">
              Early results
            </h2>
            <p className="eb-body eb-results-disclaimer">
              These numbers come from a 10-prompt stratified live run on Ollama
              (phi3:mini) and Groq (openai/gpt-oss-120b). The full 200-prompt
              benchmark is pending.
            </p>

            <div className="eb-stats-grid">
              {EARLY_RESULTS.map((stat) => (
                <article key={stat.label} className="eb-stat-cell">
                  <div className="eb-stat-top">
                    {stat.preliminary && (
                      <span className="eb-prelim-tag eb-mono">PRELIMINARY</span>
                    )}
                  </div>
                  <div className="eb-stat-numeral eb-mono">{stat.value}</div>
                  <div className="eb-stat-label">{stat.label}</div>
                  <p className="eb-stat-caption">{stat.caption}</p>
                </article>
              ))}
            </div>
          </div>
        </section>
      </main>

      {/* 7. Footer */}
      <footer id="code" className="eb-footer">
        <div className="eb-container">
          <div className="eb-footer-top">
            <div className="eb-footer-title">
              Polymorphic Intelligence &middot; Final-year major project &middot; December 2026
            </div>
            <div className="eb-footer-actions">
              <button
                type="button"
                onClick={onOpenDemo}
                className="eb-footer-link-btn eb-mono"
              >
                Open live demo
              </button>
              <a href="#top" className="eb-footer-link eb-mono">
                View the code
              </a>
            </div>
          </div>

          <div className="eb-footer-stack eb-mono">
            FASTAPI &middot; REACT &middot; OLLAMA (PHI3:MINI, LLAMA3.2:3B) &middot; GROQ
            &middot; MICROSOFT PRESIDIO &middot; SQLITE / POSTGRESQL
          </div>
        </div>
      </footer>
    </div>
  );
}
