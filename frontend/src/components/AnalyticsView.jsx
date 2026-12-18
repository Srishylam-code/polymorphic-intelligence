import React from "react";

export default function AnalyticsView({ telemetrySummary, promptByLogId }) {
  const totalQueries = telemetrySummary?.total_queries ?? 0;
  const localPct = telemetrySummary?.local_split_pct ?? 0;
  const cloudPct = telemetrySummary?.cloud_split_pct ?? 0;
  const totalSavedInr = telemetrySummary?.total_savings_inr ?? 0;
  const recentLogs = telemetrySummary?.recent_logs ?? [];
  const protectedCount = recentLogs.filter(
    (log) => log.is_sensitive || log.strict_privacy
  ).length;

  return (
    <div className="analytics-wrap">
      {/* 4 KPI Cards */}
      <section className="kpi-grid" aria-label="Summary metrics">
        <div className="kpi-card">
          <span className="kpi-label">Total queries</span>
          <span className="kpi-value mono">{totalQueries}</span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Local vs cloud split</span>
          <div className="split-bar" aria-label={`Local ${localPct}%, Cloud ${cloudPct}%`}>
            <div className="split-bar-local" style={{ width: `${localPct}%` }} />
            <div className="split-bar-cloud" style={{ width: `${cloudPct}%` }} />
          </div>
          <div className="split-legend mono">
            <span className="legend-local">{localPct}% local</span>
            <span className="legend-cloud">{cloudPct}% cloud</span>
          </div>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Money saved</span>
          <span className="kpi-value mono is-green">
            {Number(totalSavedInr) === 0
              ? "₹0"
              : Number(totalSavedInr) < 1
              ? `₹${Number(totalSavedInr).toFixed(4)}`
              : `₹${Number(totalSavedInr).toFixed(2)}`}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Sensitive prompts protected</span>
          <span className="kpi-value mono is-amber">{protectedCount}</span>
        </div>
      </section>

      {/* History Table */}
      <section className="table-card" aria-label="Query history">
        <div className="table-header">
          <h2>Request history</h2>
        </div>

        <div className="table-scroll">
          <table className="history-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Prompt</th>
                <th>C / θ</th>
                <th>Route</th>
                <th>Latency</th>
                <th>Saved</th>
                <th>Rating</th>
              </tr>
            </thead>
            <tbody>
              {recentLogs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="table-empty">
                    No requests yet. Send a prompt from the Console to see them here.
                  </td>
                </tr>
              ) : (
                recentLogs.map((log) => {
                  const isLocal = log.tier === "local_slm";
                  const isProtected = Boolean(log.is_sensitive || log.strict_privacy);
                  const promptLabel =
                    promptByLogId?.[log.id] || `sha256:${log.prompt_sha256.slice(0, 12)}…`;

                  return (
                    <tr key={log.id}>
                      <td className="mono">{log.id}</td>
                      <td className="prompt-cell" title={promptLabel}>
                        {promptLabel}
                      </td>
                      <td className="mono">
                        {Number(log.complexity_score).toFixed(2)} /{" "}
                        {Number(log.theta_route).toFixed(2)}
                      </td>
                      <td>
                        <span className={`route-tag ${isLocal ? "is-local" : "is-cloud"}`}>
                          {isLocal ? "Local" : "Cloud"}
                        </span>
                        {isProtected && (
                          <span className="route-tag is-protected">Protected</span>
                        )}
                      </td>
                      <td className="mono">{Number(log.latency_ms).toFixed(0)} ms</td>
                      <td className="mono">₹{Number(log.estimated_savings_inr).toFixed(4)}</td>
                      <td className="mono">
                        {log.user_rating === 1
                          ? "+1"
                          : log.user_rating === -1
                          ? "-1"
                          : "—"}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
