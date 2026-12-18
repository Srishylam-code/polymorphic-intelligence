# Polymorphic Intelligence — System Architecture

**An Operating System Architecture for Context-Driven Model Selection & Autonomous Decision Synthesis**

Polymorphic Intelligence treats foundation models (local Small Language Models and remote Cloud Large Language Models) as heterogeneous compute tiers managed by a deterministic OS middleware kernel. Rather than routing every request to an expensive, privacy-exposed cloud endpoint—or forcing complex reasoning onto an under-powered local model—the kernel evaluates privacy sensitivity, prompt complexity, system resource health, and historical feedback before dispatching and validating each inference request.

---

## High-Level Topology

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    React + Tailwind Telemetry Console                   │
│   [Prompt Console & Presets]  │  [Kernel Telemetry & Savings Inspector] │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTP /api/* (Vite proxy -> :8000)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     FastAPI OS Kernel Gateway (:8000)                   │
│                                                                         │
│  [1] Ingress ──► [2] Preprocessor ──► [3] Privacy Guard (Local Regex)   │
│                                              │                          │
│  [6] Kernel Router ◄── [5] Registry ◄── [4] Complexity Estimator (C)    │
│         │                                                               │
│         ├──► Local SLM Tier (Ollama: phi3:mini / llama3.2:3b, ₹0)       │
│         └──► Cloud LLM Tier (Gemini / OpenAI / Anthropic)               │
│                                              │                          │
│  [7] Output Synthesizer & Auto-Escalation ◄──┘                          │
│         │                                                               │
│  [8] Cost & Savings Telemetry ──► [9] Audit Log (Postgres / SQLite)     │
│                                              ▲                          │
│  [10] Feedback Loop (θ_route recalibration) ─┘                          │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## The 10-Step OS Middleware Pipeline

### Step 1 — Request Ingress & Policy Context
- **Component:** `backend/api/routes.py` (`POST /api/query`)
- **Responsibility:** Accepts the user prompt, optional `strict_privacy` flag, `model_override` (`auto` | `local_slm` | `cloud_llm`), optional `preferred_cloud_provider`, and `expect_json` hint.

### Step 2 — Preprocessing & Context Buffer Guard
- **Component:** `backend/core/preprocessor.py`
- **Responsibility:**
  - Normalizes Unicode (`NFKC`), strips null/control bytes, and collapses redundant whitespace.
  - Estimates token count (`tiktoken` when available, deterministic `ceil(len(words) * 1.3)` fallback).
  - Enforces configured context buffer limits (`MAX_PROMPT_TOKENS`, `LOCAL_MAX_TOKENS`), rejecting oversized payloads or truncating/chunking safely according to policy.

### Step 3 — Local Privacy Guard (Zero-Exfiltration Scanner)
- **Component:** `backend/core/privacy_guard.py`
- **Responsibility:**
  - Executes entirely locally before any network call using deterministic regex and heuristic entity detectors:
    - Email addresses
    - Phone numbers (international & Indian formats)
    - API keys & bearer tokens (`sk-...`, `AIza...`, `ghp_...`, `AKIA...`, generic high-entropy key assignments)
    - Passwords & secret assignments (`password=...`, `secret:...`, `token=...`)
    - Indian PII identifiers: Aadhaar (12-digit patterns with contextual or spaced grouping) & PAN (`[A-Z]{5}[0-9]{4}[A-Z]`)
    - Confidentiality markers (`CONFIDENTIAL`, `INTERNAL ONLY`, `NDA`, `SSN`, `PRIVATE KEY`)
  - Produces `(is_sensitive: bool, privacy_entities: list[str])`.
  - If `is_sensitive` is `True` or `strict_privacy` is enabled, external cloud APIs are **hard-blocked** and execution is pinned to the Local SLM tier.

### Step 4 — Composite Complexity Estimation ($C \in [0.0, 1.0]$)
- **Component:** `backend/core/complexity.py`
- **Responsibility:** Computes a weighted composite complexity score $C \in [0.0, 1.0]$ from four interpretable signals:
  1. **Normalized Token Length:** Scales prompt length against threshold horizons.
  2. **Code & Math Syntax Density:** Detects fenced blocks, AST/type tokens, operators, LaTeX/equations, and structured schema hints.
  3. **Multi-Constraint Indicators:** Counts numbered requirements, bullet points, conditional clauses, and output format constraints (JSON/SQL/YAML).
  4. **Deep-Reasoning Verbs:** Weighted lexicon match (`design`, `architect`, `optimize`, `prove`, `derive`, `analyze`, `debug`, `synthesize`, `tradeoff`, `distributed`, etc.).

### Step 5 — Live Model Registry & System Telemetry
- **Component:** `backend/core/registry.py`
- **Responsibility:**
  - Probes local Ollama daemon (`GET http://localhost:11434/api/tags`) with a fast timeout to discover live local models (`phi3:mini`, `llama3.2:3b`, etc.) and masks unavailable endpoints.
  - Checks configured Cloud LLM provider credentials (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`).
  - Reads host CPU and RAM utilization via `psutil` to reflect compute pressure in routing telemetry.
  - Note: Both local and cloud adapters support deterministic graceful mock fallbacks when daemons/keys are absent so the OS kernel remains testable and demonstrable offline.

### Step 6 — OS Kernel Arbitration & Routing (`C` vs. $\theta_{\text{route}}$)
- **Component:** `backend/core/router.py`
- **Responsibility:**
  - Loads active $\theta_{\text{route}}$ from `SystemState` (default `0.55`).
  - Evaluates deterministic priority rules:
    1. **Privacy Override:** If `is_sensitive` or `strict_privacy`, force `local_slm` (even over manual cloud override—security invariant).
    2. **Manual Override:** If user selected `local_slm` or `cloud_llm` (and privacy allows), honor override.
    3. **Complexity Arbitration:** If $C \le \theta_{\text{route}}$, route to `local_slm` (`cost = ₹0`); otherwise route to `cloud_llm`.
  - Emits a clear, human-readable `routing_reason` explaining the exact decision boundary.

### Step 7 — Output Synthesis, Validation & Auto-Escalation
- **Component:** `backend/core/synthesizer.py`
- **Responsibility:**
  - Dispatches the prompt to the selected adapter (`local_ollama.py` or `cloud_llms.py`) returning a unified `ModelResponse`.
  - Validates the response:
    - Non-empty content check.
    - Balanced Markdown code fence check (even number of ```` ``` ```` delimiters).
    - Valid JSON check when JSON output is explicitly requested or fenced as `json`.
    - Basic Python/JS syntax sanity check for fenced code blocks where applicable.
  - **Autonomous Escalation:** If a Local SLM response fails validation (and privacy policy does not forbid cloud escalation), the synthesizer automatically re-dispatches to the Cloud LLM tier and sets `fallback_triggered = True`.

### Step 8 — Cost & Savings Accounting
- **Component:** `backend/core/config.py` + `backend/api/routes.py`
- **Responsibility:**
  - Computes actual inference cost in `USD` and `INR` (`cost_usd`, `cost_inr`) using per-model token pricing tables.
  - Computes `estimated_savings_usd` and `estimated_savings_inr`: when served by the Local SLM (`₹0`), calculates the counterfactual cost had the same token volume been processed by the baseline Cloud LLM.

### Step 9 — Anonymized Audit Persistence
- **Component:** `backend/db/database.py` & `backend/db/models.py`
- **Responsibility:**
  - Uses async SQLAlchemy with **PostgreSQL 16 (`asyncpg`)** as primary store and **automatic transparent SQLite (`aiosqlite`) fallback** if PostgreSQL is unreachable.
  - Persists SHA-256 prompt hashes (never raw PII prompts), complexity metrics, routing metadata, latency, costs, and feedback scores in `ExecutionLog`, alongside kernel parameters in `SystemState`.

### Step 10 — Closed-Loop Threshold Recalibration ($\theta_{\text{route}}$)
- **Component:** `backend/db/feedback_loop.py` (`POST /api/feedback`)
- **Responsibility:**
  - Accepts user rating (`+1` or `-1`) for a given `log_id`.
  - Updates `ExecutionLog.user_rating` and recalibrates `SystemState.theta_route`:
    - If a **Local SLM** execution receives `-1` on a borderline query ($C \ge \theta_{\text{route}} - 0.15$), **decreases** $\theta_{\text{route}}$ by `0.02` (making the kernel more eager to escalate borderline queries to Cloud).
    - If a **Local SLM** execution receives `+1`, **increases** $\theta_{\text{route}}$ by `0.01` (allowing the kernel to trust Local SLM on slightly higher complexity).
    - Clamps $\theta_{\text{route}} \in [0.25, 0.85]$.
