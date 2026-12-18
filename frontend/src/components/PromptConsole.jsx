import React, { useEffect, useRef, useState } from "react";
import MarkdownRenderer from "./MarkdownRenderer";

export const DEMO_PRESETS = [
  {
    id: "date",
    label: "Simple date conversion",
    hint: "Short formatting task",
    route: "Local",
    prompt: "Convert 2026-12-15 to DD/MM/YYYY and MM/DD/YYYY formats.",
  },
  {
    id: "pii",
    label: "Sensitive data check",
    hint: "Email, key, and ID stay on this machine",
    route: "Protected",
    prompt:
      "Draft an incident note for alice.sharma@acme.in and rotate exposed key sk-proj-99887766554433221100aabbcc (Aadhaar: 2345 6789 0123).",
  },
  {
    id: "arch",
    label: "Distributed system design",
    hint: "Long reasoning task for a stronger model",
    route: "Cloud",
    prompt:
      "Design and architect a fault-tolerant distributed rate-limiting service using Redis and consistent hashing. Analyze latency vs. consistency trade-offs, prove safety under network partitions, optimize memory overhead, and provide Python pseudocode.",
  },
];

function ThumbIcon({ direction }) {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={direction === "down" ? { transform: "rotate(180deg)" } : undefined}
    >
      <path d="M7 10v12" />
      <path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z" />
    </svg>
  );
}

function StopSquareIcon() {
  return (
    <svg
      width="12"
      height="12"
      viewBox="0 0 12 12"
      fill="currentColor"
      aria-hidden="true"
    >
      <rect x="1" y="1" width="10" height="10" rx="2" />
    </svg>
  );
}

export default function PromptConsole({
  messages,
  prompt,
  setPrompt,
  isLoading,
  onSubmit,
  onStop,
  onFeedback,
  onSuggestionFeedback,
  selectedMessageId,
  onSelectMessage,
  onOpenMobileInspector,
  feedbackNotice,
  onDismissNotice,
}) {
  const scrollRef = useRef(null);
  const [copiedId, setCopiedId] = useState(null);
  const [previewOpenId, setPreviewOpenId] = useState(null);
  const copyTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    };
  }, []);

  const handleCopyTailoredPrompt = async (e, msgId, text) => {
    e.stopPropagation();
    if (!text) return;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      }
      setCopiedId(msgId);
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      copyTimerRef.current = setTimeout(() => {
        setCopiedId((curr) => (curr === msgId ? null : curr));
      }, 2000);
    } catch {
      // Fallback: reveal the prompt preview so user can copy manually
      setPreviewOpenId(msgId);
    }
  };

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isLoading]);

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!isLoading) onSubmit(prompt);
    }
  };

  const handleCardKeyDown = (e, msg) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelectMessage(msg);
    }
  };

  return (
    <section className="chat-column" aria-label="Prompt console">
      {feedbackNotice && (
        <div className="notice-banner" role="status">
          <span>{feedbackNotice}</span>
          <button
            type="button"
            className="notice-dismiss"
            onClick={onDismissNotice}
            aria-label="Dismiss notification"
          >
            ×
          </button>
        </div>
      )}

      <div ref={scrollRef} className="chat-feed">
        <div className="chat-feed-inner">
          {messages.length === 0 ? (
          <div className="chat-empty">
            <p className="eyebrow">Prompt console</p>
            <h2>Ask a question. See which model answers it.</h2>
            <p>
              Every prompt is scanned on this machine first. Everyday questions stay local.
              Harder ones can go to the cloud. Sensitive data does not leave.
            </p>
            <div className="preset-cards">
              {DEMO_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  disabled={isLoading}
                  className={`preset-card route-${preset.route.toLowerCase()}`}
                  onClick={() => onSubmit(preset.prompt)}
                >
                  <span className="preset-card-copy">
                    <span className="preset-card-title">{preset.label}</span>
                    <span className="preset-card-hint">{preset.hint}</span>
                  </span>
                  <span className={`route-tag is-${preset.route.toLowerCase()}`}>{preset.route}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            if (msg.role === "user") {
              return (
                <div key={msg.id} className="msg-user-row">
                  <div className="msg-user-bubble">{msg.text}</div>
                </div>
              );
            }

            if (msg.role === "error") {
              return (
                <div key={msg.id} className="msg-error" role="alert">
                  {msg.text}
                </div>
              );
            }

            if (msg.role === "stopped") {
              return (
                <div key={msg.id} className="msg-stopped" role="status">
                  {msg.text}
                </div>
              );
            }

            const tel = msg.telemetry;
            const isSelected = selectedMessageId === msg.id;
            const isProtected = Boolean(tel.is_sensitive || tel.strict_privacy);
            const rec = msg.recommendation;
            const isHandoff = msg.handled === false && rec;

            return (
              <div
                key={msg.id}
                role="button"
                tabIndex={0}
                aria-pressed={isSelected}
                onClick={() => onSelectMessage(msg)}
                onKeyDown={(e) => handleCardKeyDown(e, msg)}
                className={`msg-assistant-card${isSelected ? " is-selected" : ""}`}
              >
                {isHandoff ? (
                  <div className="handoff-card">
                    <div className="handoff-header">
                      <h3 className="handoff-title">Can&apos;t do this one here</h3>
                      <div className="handoff-meta">
                        <span className="handoff-tag">{msg.classification?.subject || "general"}</span>
                        <span className="handoff-tag">{msg.classification?.domain || "general"}</span>
                      </div>
                    </div>

                    <div
                      className={`handoff-best${
                        rec.source === "privacy_rule" ? " is-protected" : ""
                      }`}
                    >
                      <div className="handoff-best-top">
                        <div>
                          <span className="handoff-best-label">Best tool for this</span>
                          <div className="handoff-tool-line">
                            <strong>{rec.name}</strong>
                            <span className="handoff-vendor">· {rec.vendor}</span>
                          </div>
                        </div>
                        <span
                          className={`handoff-source-tag${
                            rec.source === "learned" ? " is-learned" : ""
                          }`}
                        >
                          {rec.source === "learned"
                            ? `Learned from ${rec.rating_count} ratings`
                            : "Suggested"}
                        </span>
                      </div>
                      <p className="handoff-reason">{rec.reason}</p>
                      {rec.source !== "privacy_rule" && rec.tailored_prompt && (
                        <div
                          className="handoff-prompt-actions"
                          onClick={(e) => e.stopPropagation()}
                          onKeyDown={(e) => e.stopPropagation()}
                        >
                          <div className="handoff-prompt-btn-row">
                            <button
                              type="button"
                              className={`copy-prompt-btn${
                                copiedId === msg.id ? " is-copied" : ""
                              }`}
                              onClick={(e) =>
                                handleCopyTailoredPrompt(
                                  e,
                                  msg.id,
                                  rec.tailored_prompt
                                )
                              }
                            >
                              {copiedId === msg.id
                                ? `Copied for ${rec.name}`
                                : `Copy prompt for ${rec.name}`}
                            </button>
                            <button
                              type="button"
                              className="preview-prompt-btn"
                              aria-expanded={previewOpenId === msg.id}
                              onClick={(e) => {
                                e.stopPropagation();
                                setPreviewOpenId((curr) =>
                                  curr === msg.id ? null : msg.id
                                );
                              }}
                            >
                              {previewOpenId === msg.id
                                ? "Hide spec"
                                : "Preview spec"}
                            </button>
                          </div>
                          {previewOpenId === msg.id && (
                            <pre className="handoff-prompt-preview">
                              {rec.tailored_prompt}
                            </pre>
                          )}
                        </div>
                      )}
                    </div>

                    {rec.alternatives && rec.alternatives.length > 0 && (
                      <div className="handoff-alts">
                        <span className="handoff-alts-label">Also consider</span>
                        <ul className="handoff-alt-list">
                          {rec.alternatives.map((alt) => (
                            <li key={alt.id} className="handoff-alt-item">
                              <strong>{alt.name}</strong>
                              <span className="handoff-vendor"> ({alt.vendor})</span>
                              <span> — {alt.reason}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <div
                      className="handoff-footer"
                      onClick={(e) => e.stopPropagation()}
                      onKeyDown={(e) => e.stopPropagation()}
                    >
                      <span className="handoff-verified">
                        Suggestions last verified Dec 2026
                      </span>
                      <div className="rating-group">
                        {onOpenMobileInspector && (
                          <button
                            type="button"
                            onClick={() => onOpenMobileInspector(msg)}
                            className="routing-details-mobile-btn"
                          >
                            Routing details
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={msg.suggestionRating !== null && msg.suggestionRating !== undefined}
                          onClick={() => onSuggestionFeedback(msg.logId, 1)}
                          className={`rating-btn${msg.suggestionRating === 1 ? " is-up" : ""}`}
                        >
                          Good suggestion
                        </button>
                        <button
                          type="button"
                          disabled={msg.suggestionRating !== null && msg.suggestionRating !== undefined}
                          onClick={() => onSuggestionFeedback(msg.logId, -1)}
                          className={`rating-btn${msg.suggestionRating === -1 ? " is-down" : ""}`}
                        >
                          Bad suggestion
                        </button>
                      </div>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="msg-answer-body">
                      <MarkdownRenderer content={msg.text} />
                    </div>

                    <div className="msg-card-footer">
                      <span className="msg-meta-text">
                        <span className="mono">{tel.selected_model}</span>
                        {isProtected && (
                          <>
                            <span className="dot-sep" aria-hidden="true">·</span>
                            <span className="protected-text">Protected</span>
                          </>
                        )}
                      </span>

                      <div
                        className="rating-group"
                        onClick={(e) => e.stopPropagation()}
                        onKeyDown={(e) => e.stopPropagation()}
                      >
                        {onOpenMobileInspector && (
                          <button
                            type="button"
                            onClick={() => onOpenMobileInspector(msg)}
                            className="routing-details-mobile-btn"
                          >
                            Routing details
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={msg.rating !== null && msg.rating !== undefined}
                          onClick={() => onFeedback(msg.logId, 1)}
                          className={`rating-btn${msg.rating === 1 ? " is-up" : ""}`}
                          aria-label="Rate answer helpful"
                        >
                          <ThumbIcon direction="up" />
                          <span>Helpful</span>
                        </button>
                        <button
                          type="button"
                          disabled={msg.rating !== null && msg.rating !== undefined}
                          onClick={() => onFeedback(msg.logId, -1)}
                          className={`rating-btn${msg.rating === -1 ? " is-down" : ""}`}
                          aria-label="Rate answer not helpful"
                        >
                          <ThumbIcon direction="down" />
                          <span>Needs cloud</span>
                        </button>
                      </div>
                    </div>
                  </>
                )}
              </div>
            );
          })
        )}

          {isLoading && (
            <div className="loading-row" aria-live="polite">
              Routing prompt and generating answer…
            </div>
          )}
        </div>
      </div>

      {/* Sticky Composer */}
      <div className="composer-area">
        <div className="composer-inner">
        {messages.length > 0 && (
          <div className="preset-row" aria-label="Preset prompts">
            {DEMO_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                disabled={isLoading}
                className="preset-chip"
                onClick={() => onSubmit(preset.prompt)}
              >
                {preset.label}
              </button>
            ))}
          </div>
        )}

        <form
          className="composer-form"
          onSubmit={(e) => {
            e.preventDefault();
            onSubmit(prompt);
          }}
        >
          <textarea
            rows={2}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Write a prompt… (Enter to send, Shift+Enter for new line)"
            aria-label="Prompt input"
            className="composer-input"
          />
          {isLoading ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Stop generating"
              title="Stop generating"
              className="stop-btn"
            >
              <StopSquareIcon />
              <span>Stop</span>
            </button>
          ) : (
            <button
              type="submit"
              disabled={!prompt.trim()}
              className="send-btn"
            >
              Send
            </button>
          )}
        </form>
        </div>
      </div>
    </section>
  );
}
