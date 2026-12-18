import React from "react";

const FEATURE_ROWS = [
  { key: "L", label: "Length" },
  { key: "R", label: "Reasoning" },
  { key: "K", label: "Code / math" },
  { key: "S", label: "Constraints" },
  { key: "D", label: "Domain" },
];

function formatInr(value) {
  const amount = Number(value) || 0;
  if (amount === 0) return "₹0";
  if (amount < 1 && amount > -1) return `₹${amount.toFixed(4)}`;
  return `₹${amount.toFixed(2)}`;
}

function PanelRightIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect width="18" height="18" x="3" y="3" rx="2" />
      <path d="M15 3v18" />
    </svg>
  );
}

function InspectorBody({ selectedMessage, telemetry, summary }) {
  if (!telemetry) {
    const recent = summary?.recent_logs?.slice(0, 5) || [];
    return (
      <>
        <div className="inspector-intro">
          <p className="inspector-lead">
            Send a prompt on the left. This panel then shows the privacy check,
            the complexity score, and the model that answered.
          </p>
        </div>

        <div className="stat-tiles">
          <div className="stat-tile">
            <div className="stat-tile-label">Queries</div>
            <div className="stat-tile-value mono">{summary?.total_queries ?? 0}</div>
          </div>
          <div className="stat-tile">
            <div className="stat-tile-label">Local / cloud</div>
            <div className="stat-tile-value mono">
              {summary?.local_split_pct ?? 0}%
              <span className="stat-tile-sub"> / {summary?.cloud_split_pct ?? 0}%</span>
            </div>
          </div>
          <div className="stat-tile">
            <div className="stat-tile-label">Saved</div>
            <div className="stat-tile-value mono is-savings">
              {formatInr(summary?.total_savings_inr)}
            </div>
          </div>
        </div>

        <div className="features-section">
          <h4 className="section-subhead">Recent routes</h4>
          {recent.length === 0 ? (
            <p className="inspector-empty">No prompts yet. Try one of the examples.</p>
          ) : (
            <ul className="mini-log-list">
              {recent.map((log) => {
                const isLocal = log.tier === "local_slm";
                const isHanded = log.tier === "handoff";
                return (
                  <li key={log.id} className="mini-log">
                    <span
                      className={`route-tag ${
                        isHanded ? "is-handoff" : isLocal ? "is-local" : "is-cloud"
                      }`}
                    >
                      {isHanded ? "Handoff" : isLocal ? "Local" : "Cloud"}
                    </span>
                    <span className="mini-log-model">{log.selected_model}</span>
                    <span className="mini-log-time mono">
                      {isHanded ? "n/a" : `${Number(log.latency_ms).toFixed(0)} ms`}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </>
    );
  }

  const isHandoff =
    (selectedMessage && selectedMessage.handled === false) ||
    telemetry.tier === "handoff" ||
    telemetry.handled === false;
  const isLocal = telemetry.tier === "local_slm";
  const isProtected = Boolean(telemetry.is_sensitive || telemetry.strict_privacy);
  const cVal = Number(telemetry.complexity_score ?? 0);
  const thetaVal = Number(telemetry.theta_route ?? 0.55);
  const cPct = Math.max(2, Math.min(98, cVal * 100));
  const thetaPct = Math.max(5, Math.min(95, thetaVal * 100));
  const features = telemetry.feature_vector || telemetry.complexity_breakdown || {};
  const entities = telemetry.privacy_entities || [];

  const handoffDomain =
    selectedMessage?.classification?.domain || telemetry.task_domain || "specialized";
  const handoffTool =
    selectedMessage?.recommendation?.name || telemetry.selected_model || "an external tool";

  const verdictText = isHandoff
    ? "Handed off"
    : isLocal && isProtected
    ? "Stayed local: sensitive data"
    : isLocal
    ? "Ran on your device"
    : "Sent to the cloud";

  const verdictClass = isHandoff
    ? "tier-handoff"
    : isProtected
    ? "is-protected"
    : isLocal
    ? "tier-local"
    : "tier-cloud";

  const reasonLine = isHandoff
    ? `This needs ${handoffDomain} generation, which this system does not do. Best tool: ${handoffTool}.`
    : telemetry.routing_reason;

  const privacyDetail = telemetry.is_sensitive
    ? `Detected: ${entities.join(", ")}`
    : telemetry.strict_privacy
    ? "Strict privacy enabled — cloud blocked"
    : "No PII or credentials found";

  const steps = isHandoff
    ? [
        {
          title: "Preprocess",
          detail: `${telemetry.tokens_in} input tokens normalized`,
          tone: "green",
        },
        {
          title: "Privacy check",
          detail: privacyDetail,
          tone: isProtected ? "amber" : "green",
        },
        {
          title: "Complexity scored",
          detail: `C = ${cVal.toFixed(2)} vs threshold θ = ${thetaVal.toFixed(2)}`,
          tone: "indigo",
        },
        {
          title: "Handoff",
          detail: `${selectedMessage?.handoffReason || "HANDOFF"} → ${handoffTool}`,
          tone: isProtected ? "amber" : "indigo",
        },
      ]
    : [
        {
          title: "Preprocess",
          detail: `${telemetry.tokens_in} input tokens normalized`,
          tone: "green",
        },
        {
          title: "Privacy check",
          detail: privacyDetail,
          tone: isProtected ? "amber" : "green",
        },
        {
          title: "Complexity scored",
          detail: `C = ${cVal.toFixed(2)} vs threshold θ = ${thetaVal.toFixed(2)}`,
          tone: isLocal ? "green" : "indigo",
        },
        {
          title: "Routed",
          detail: `${verdictText} (${telemetry.selected_model})`,
          tone: isProtected ? "amber" : isLocal ? "green" : "indigo",
        },
        {
          title: "Output verified",
          detail: telemetry.fallback_triggered
            ? "Local validation failed; escalated safely"
            : telemetry.validation_passed === false
            ? "Returned with validation warning"
            : "Format & syntax checks passed",
          tone: telemetry.validation_passed === false ? "amber" : "green",
        },
      ];

  return (
    <>
      {/* 1. Verdict + plain-English reason */}
      <div className={`verdict-block ${verdictClass}`}>
        <div className="verdict-title-row">
          <h3 className="verdict-title">{verdictText}</h3>
          {isHandoff && <span className="route-tag is-handoff">Handed off</span>}
          {isProtected && <span className="route-tag is-protected">Protected</span>}
        </div>
        <p className="verdict-reason">{reasonLine}</p>
      </div>

      {/* 2. Lane / meter: marker for C against theta cutoff */}
      <div className="meter-section">
        <div className="meter-header">
          <span>Complexity vs cutoff</span>
          <span className="mono">
            C = {cVal.toFixed(2)} · θ = {thetaVal.toFixed(2)}
          </span>
        </div>

        <div
          className="meter-track"
          role="img"
          aria-label={`complexity ${cVal.toFixed(2)}, cutoff ${thetaVal.toFixed(2)}`}
        >
          <div className="meter-zone-local" style={{ width: `${thetaPct}%` }} aria-hidden="true" />
          <div className="meter-zone-cloud" aria-hidden="true" />
          <div
            className="meter-theta-line"
            style={{ left: `${thetaPct}%` }}
            title={`θ cutoff = ${thetaVal.toFixed(2)}`}
          />
          <div
            className={`meter-c-marker ${isLocal ? "is-local" : "is-cloud"}`}
            style={{ left: `${cPct}%` }}
            title={`Complexity C = ${cVal.toFixed(2)}`}
          />
        </div>

        <div className="meter-zones-row" aria-hidden="true">
          <span>Local zone</span>
          <span>Cloud zone</span>
        </div>

        <div className="meter-legend mono">
          <span>0.00</span>
          <span>θ = {thetaVal.toFixed(2)}</span>
          <span>1.00</span>
        </div>
      </div>

      {/* 3. Three stat tiles */}
      <div className="stat-tiles">
        <div className="stat-tile">
          <div className="stat-tile-label">Time</div>
          <div className="stat-tile-value mono">
            {isHandoff ? "n/a" : `${Number(telemetry.latency_ms).toFixed(0)} ms`}
          </div>
        </div>
        <div className="stat-tile">
          <div className="stat-tile-label">Tokens in / out</div>
          <div className="stat-tile-value mono">
            {telemetry.tokens_in} / {isHandoff ? "n/a" : telemetry.tokens_out}
          </div>
        </div>
        <div className="stat-tile">
          <div className="stat-tile-label">₹ saved</div>
          <div className="stat-tile-value mono is-savings">
            {formatInr(telemetry.estimated_savings_inr)}
          </div>
        </div>
      </div>

      {/* 4. Five feature bars (only for handled prompts) */}
      {!isHandoff && (
        <div className="features-section">
          <h4 className="section-subhead">Complexity features</h4>
          {FEATURE_ROWS.map((row) => {
            const val = Math.max(0, Math.min(1, Number(features[row.key] ?? 0)));
            return (
              <div key={row.key} className="feature-row">
                <span className="feature-name">{row.label}</span>
                <div className="feature-bar-bg">
                  <div
                    className={`feature-bar-fill${isLocal ? " is-local" : ""}`}
                    style={{ width: `${val * 100}%` }}
                  />
                </div>
                <span className="feature-val mono">{val.toFixed(2)}</span>
              </div>
            );
          })}
        </div>
      )}

      {/* 5. Vertical pipeline stepper */}
      <div className="features-section">
        <h4 className="section-subhead">Execution pipeline</h4>
        <ol className="stepper-list">
          {steps.map((step, index) => {
            const dotClass =
              step.tone === "amber"
                ? "is-amber"
                : step.tone === "indigo"
                ? "is-indigo"
                : "";
            return (
              <li key={step.title} className="stepper-item">
                <span className={`step-dot mono ${dotClass}`} aria-hidden="true">
                  {index + 1}
                </span>
                <div className="step-text">
                  <span className="step-title">{step.title}</span>
                  <span className="step-detail">{step.detail}</span>
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </>
  );
}

export default function RoutingInspector({
  selectedMessage,
  telemetry,
  summary,
  isOpen = true,
  onToggle,
  unseenTone = null,
  mobileOpen = false,
  onCloseMobile,
}) {
  return (
    <>
      <aside
        id="routing-inspector"
        className={`inspector-pane${isOpen ? "" : " is-collapsed"}`}
        aria-label="Routing inspector"
      >
        {isOpen ? (
          <div className="inspector-card">
            <div className="inspector-header">
              <h2 className="inspector-heading">
                {telemetry ? "Routing inspector" : "Why a model is chosen"}
              </h2>
              {onToggle && (
                <button
                  type="button"
                  onClick={onToggle}
                  aria-expanded={true}
                  aria-controls="routing-inspector"
                  aria-label="Hide inspector"
                  title="Hide inspector (i)"
                  className="inspector-toggle-btn"
                >
                  <PanelRightIcon />
                  <span>Hide inspector</span>
                </button>
              )}
            </div>
            <div className="inspector-scroll">
              <InspectorBody
                selectedMessage={selectedMessage}
                telemetry={telemetry}
                summary={summary}
              />
            </div>
          </div>
        ) : (
          <div className="inspector-rail">
            <button
              type="button"
              onClick={onToggle}
              aria-expanded={false}
              aria-controls="routing-inspector"
              aria-label="Show inspector"
              title="Show inspector (i)"
              className="rail-toggle-btn"
            >
              {unseenTone && (
                <span
                  className={`rail-status-dot is-${unseenTone}`}
                  aria-label={`New ${unseenTone} routing verdict`}
                />
              )}
              <PanelRightIcon />
              <span className="sr-only">Show inspector</span>
            </button>
          </div>
        )}
      </aside>

      {mobileOpen && (
        <div className="mobile-sheet-layer">
          <div
            className="mobile-sheet-backdrop"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div
            className="mobile-sheet"
            role="dialog"
            aria-modal="true"
            aria-label="Routing inspector"
          >
            <div className="mobile-sheet-handle" aria-hidden="true" />
            <div className="inspector-header">
              <h2 className="inspector-heading">
                {telemetry ? "Routing inspector" : "Why a model is chosen"}
              </h2>
              <button
                type="button"
                onClick={onCloseMobile}
                aria-expanded={true}
                aria-controls="routing-inspector"
                aria-label="Hide inspector"
                className="inspector-toggle-btn"
              >
                <PanelRightIcon />
                <span>Hide inspector</span>
              </button>
            </div>
            <div className="inspector-scroll">
              <InspectorBody
                selectedMessage={selectedMessage}
                telemetry={telemetry}
                summary={summary}
              />
            </div>
          </div>
        </div>
      )}
    </>
  );
}
