import React, { useEffect, useState, useCallback, useRef } from "react";
import LandingPage from "./components/LandingPage";
import PromptConsole from "./components/PromptConsole";
import RoutingInspector from "./components/RoutingInspector";
import AnalyticsView from "./components/AnalyticsView";

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const [messages, setMessages] = useState([]);
  const [prompt, setPrompt] = useState("");
  const [strictPrivacy, setStrictPrivacy] = useState(false);
  const [allowRedactedConsent] = useState(false);
  const [costPressure] = useState(0.0);
  const [modelOverride] = useState("auto");
  const [isLoading, setIsLoading] = useState(false);
  const [telemetrySummary, setTelemetrySummary] = useState(null);
  const [selectedMessage, setSelectedMessage] = useState(null);
  const [feedbackNotice, setFeedbackNotice] = useState("");
  const [promptByLogId, setPromptByLogId] = useState({});
  const [inspectorOpen, setInspectorOpen] = useState(() => {
    try {
      const saved = window.localStorage.getItem("pi.inspectorOpen");
      return saved === null ? true : saved === "true";
    } catch {
      return true;
    }
  });
  const [unseenVerdictTone, setUnseenVerdictTone] = useState(null);
  const [mobileSheetOpen, setMobileSheetOpen] = useState(false);
  const abortControllerRef = useRef(null);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  const handleStop = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem("pi.inspectorOpen", String(inspectorOpen));
    } catch {
      // Ignore storage failures (e.g. private browsing restrictions)
    }
  }, [inspectorOpen]);

  const toggleInspector = useCallback(() => {
    if (typeof window !== "undefined" && window.innerWidth < 900) {
      setMobileSheetOpen((prev) => !prev);
      return;
    }
    setInspectorOpen((prev) => {
      const next = !prev;
      if (next) setUnseenVerdictTone(null);
      return next;
    });
  }, []);

  useEffect(() => {
    if (activeTab !== "console") return undefined;

    const onKeyDown = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const target = e.target;
      const tag = target?.tagName?.toUpperCase();
      if (
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        target?.isContentEditable
      ) {
        return;
      }
      if (e.key === "Escape" && mobileSheetOpen) {
        setMobileSheetOpen(false);
        return;
      }
      if (e.key.toLowerCase() === "i") {
        e.preventDefault();
        toggleInspector();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeTab, mobileSheetOpen, toggleInspector]);

  const fetchTelemetry = useCallback(async () => {
    try {
      const res = await fetch("/api/telemetry");
      if (res.ok) {
        const data = await res.json();
        setTelemetrySummary(data);
      }
    } catch {
      // Backend unreachable
    }
  }, []);

  useEffect(() => {
    fetchTelemetry();
  }, [fetchTelemetry]);

  const handleSubmit = async (rawPrompt) => {
    const trimmed = (rawPrompt || "").trim();
    if (!trimmed || isLoading) return;

    const userMsg = {
      id: `u-${Date.now()}`,
      role: "user",
      text: trimmed,
    };
    setMessages((prev) => [...prev, userMsg]);
    setPrompt("");
    setIsLoading(true);
    setFeedbackNotice("");

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const res = await fetch("/api/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          prompt: trimmed,
          strict_privacy: strictPrivacy,
          allow_redacted_cloud_consent: allowRedactedConsent && !strictPrivacy,
          cost_pressure: costPressure,
          model_override: modelOverride,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || `Kernel error (${res.status})`);
      }

      const aiMsg = {
        id: `a-${data.log_id}-${Date.now()}`,
        role: "assistant",
        logId: data.log_id,
        prompt: trimmed,
        text: data.response.text,
        isMock: data.response.is_mock,
        handled: data.handled !== false,
        handoffReason: data.handoff_reason || null,
        classification: data.classification || null,
        recommendation: data.recommendation || null,
        telemetry: data.telemetry,
        rating: null,
        suggestionRating: null,
      };
      setMessages((prev) => [...prev, aiMsg]);
      setSelectedMessage(aiMsg);
      setPromptByLogId((prev) => ({ ...prev, [data.log_id]: trimmed }));

      if (!inspectorOpen && typeof window !== "undefined" && window.innerWidth >= 900) {
        const tel = data.telemetry || {};
        const isHandoff = data.handled === false || tel.tier === "handoff";
        const isProtected = Boolean(tel.is_sensitive || tel.strict_privacy);
        const tone = isHandoff
          ? "handoff"
          : isProtected
          ? "protected"
          : tel.tier === "local_slm"
          ? "local"
          : "cloud";
        setUnseenVerdictTone(tone);
      }

      await fetchTelemetry();
    } catch (err) {
      if (err?.name === "AbortError") {
        setMessages((prev) => [
          ...prev,
          {
            id: `s-${Date.now()}`,
            role: "stopped",
            text: "Generation stopped.",
          },
        ]);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            id: `e-${Date.now()}`,
            role: "error",
            text: err.message || "Could not reach the backend server.",
          },
        ]);
      }
    } finally {
      abortControllerRef.current = null;
      setIsLoading(false);
    }
  };

  const handleFeedback = async (logId, rating) => {
    try {
      const res = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ log_id: logId, rating }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Feedback request failed");
      }

      setMessages((prev) =>
        prev.map((m) => (m.logId === logId ? { ...m, rating } : m))
      );

      if (data.threshold_updated) {
        setFeedbackNotice(
          `Threshold updated: ${data.theta_before.toFixed(2)} → ${data.theta_after.toFixed(2)}. ${data.message}`
        );
      } else {
        setFeedbackNotice(data.message);
      }
      await fetchTelemetry();
    } catch (err) {
      setFeedbackNotice(`Feedback error: ${err.message}`);
    }
  };

  const handleSuggestionFeedback = async (logId, rating) => {
    try {
      const res = await fetch("/api/suggestion-feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ log_id: logId, rating }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Suggestion feedback failed");
      }

      setMessages((prev) =>
        prev.map((m) => (m.logId === logId ? { ...m, suggestionRating: rating } : m))
      );
      setFeedbackNotice(data.message);
      await fetchTelemetry();
    } catch (err) {
      setFeedbackNotice(`Suggestion feedback error: ${err.message}`);
    }
  };

  const dbLabel = telemetrySummary?.system?.db_backend === "postgresql" ? "PostgreSQL" : "SQLite";

  if (activeTab === "overview") {
    return (
      <LandingPage
        onOpenDemo={() => {
          setActiveTab("console");
          window.scrollTo(0, 0);
        }}
        onOpenAnalytics={() => {
          setActiveTab("analytics");
          window.scrollTo(0, 0);
        }}
      />
    );
  }

  return (
    <div className={`app-shell${activeTab === "console" ? " is-console" : ""}`}>
      <header className="app-header">
        <div className="header-left">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true" />
            <div className="brand-copy">
              <h1 className="brand-name">Polymorphic Intelligence</h1>
              <p className="brand-tag">Local when it can. Cloud when it should.</p>
            </div>
          </div>

          <div className="nav-tabs" role="tablist" aria-label="Workspace views">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "overview"}
              onClick={() => setActiveTab("overview")}
              className="nav-tab"
            >
              Overview
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "console"}
              onClick={() => setActiveTab("console")}
              className="nav-tab"
            >
              Console
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "analytics"}
              onClick={() => setActiveTab("analytics")}
              className="nav-tab"
            >
              Analytics
            </button>
          </div>
        </div>

        <div className="header-right">
          <span className="status-chip">{dbLabel}</span>
          <div className={`privacy-switch-wrap${strictPrivacy ? " is-on" : ""}`}>
            <label htmlFor="strict-privacy-switch" className="switch-label">
              {strictPrivacy ? "Strict privacy on" : "Strict privacy"}
            </label>
            <button
              id="strict-privacy-switch"
              type="button"
              role="switch"
              aria-checked={strictPrivacy}
              onClick={() => setStrictPrivacy((prev) => !prev)}
              className="switch-btn"
            >
              <span className="switch-thumb" />
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className={`main-content${activeTab === "console" ? " is-console-main" : ""}`}>
        {activeTab === "console" ? (
          <div className={`console-grid${inspectorOpen ? "" : " is-collapsed"}`}>
            <PromptConsole
              messages={messages}
              prompt={prompt}
              setPrompt={setPrompt}
              isLoading={isLoading}
              onSubmit={handleSubmit}
              onStop={handleStop}
              onFeedback={handleFeedback}
              onSuggestionFeedback={handleSuggestionFeedback}
              selectedMessageId={selectedMessage?.id}
              onSelectMessage={setSelectedMessage}
              onOpenMobileInspector={(msg) => {
                setSelectedMessage(msg);
                setMobileSheetOpen(true);
              }}
              feedbackNotice={feedbackNotice}
              onDismissNotice={() => setFeedbackNotice("")}
            />
            <RoutingInspector
              selectedMessage={selectedMessage}
              telemetry={selectedMessage?.telemetry || null}
              summary={telemetrySummary}
              isOpen={inspectorOpen}
              onToggle={toggleInspector}
              unseenTone={unseenVerdictTone}
              mobileOpen={mobileSheetOpen}
              onCloseMobile={() => setMobileSheetOpen(false)}
            />
          </div>
        ) : (
          <AnalyticsView
            telemetrySummary={telemetrySummary}
            promptByLogId={promptByLogId}
          />
        )}
      </main>
    </div>
  );
}
