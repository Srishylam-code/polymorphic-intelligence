# Polymorphic Intelligence — Full Product & Architecture Document

**Version:** 1.0  
**Last Updated:** 2026-12-16  
**Project Root:** `C:\Users\srish\.gemini\antigravity\scratch\polymorphic-intelligence`  

---

## 1. Executive Summary

**Polymorphic Intelligence** is a privacy-first AI routing middleware and decision-synthesis application built with **FastAPI**, **React**, and **SQLAlchemy (PostgreSQL / SQLite fallback)**. Instead of sending every user request to an expensive, external Cloud Large Language Model (LLM), it evaluates each prompt through an OS-inspired kernel pipeline—screening for sensitive data locally, scoring prompt complexity, checking host system load, routing to the optimal compute tier (on-device Small Language Model vs. Cloud LLM), validating outputs with privacy-safe fallback, recommending specialized external tools when a task falls outside text/code generation, and learning continuously from user ratings.

### Core Value Propositions
1. **Cost Efficiency:** Routine formatting, conversions, and simple coding stay on local Ollama weights (`phi3:mini`) at `₹0` marginal API cost.
2. **Privacy-by-Architecture:** A local hybrid Regex + Microsoft Presidio / spaCy NER scanner detects PII, credentials, and Indian identifiers (`Aadhaar`, `PAN`) before any network call—enforcing a hard local-only lock (including during fallback).
3. **Explainability:** Every response in the Console is paired with a live **Routing Inspector** detailing the exact verdict, complexity score vs. cutoff meter, latency, tokens, rupees saved, 5-feature breakdown, and 5-step execution pipeline.
4. **Honest Capability Handoffs:** Unsupported tasks (image/video/audio generation, workflow automation, or native `.xlsx`/`.pptx`/`.docx` file creation) trigger an explicit *"Can't do this one here"* card recommending vetted external tools (unless sensitive data forces staying on-device).
5. **Closed-Loop Adaptation:** User ratings recalibrate the routing threshold ($\theta_{\text{route}}$), update Thompson Sampling `Beta(α, β)` posteriors, and re-rank external tool suggestions via Beta posterior mean once sufficient ratings accumulate.

---

## 2. Target Users & Primary Use Cases

| Persona | Primary Need | How Polymorphic Intelligence Helps |
|---|---|---|
| **Developers & Engineers** | Fast everyday syntax/SQL help without leaking API keys or paying for routine prompts | Local regex + NER blocks `sk-...` keys, passwords, and SSH keys locally while escalating distributed architecture tasks to Cloud LLMs. |
| **Healthcare, Legal & Finance Teams** | Zero-exfiltration handling of patient records, contracts, PAN/Aadhaar, and payroll | Unlabeled names (e.g., *"Review medical chart for Rahul Verma"*) stay on-device; native `.xlsx` / `.docx` tasks hand off safely or lock locally if PII is present. |
| **Cost-Conscious SaaS Teams** | Cut cloud LLM API spend while maintaining answer quality parity | Dynamic complexity scoring offloads simple traffic locally and tracks counterfactual `₹` savings in real time. |

---

## 3. System Architecture & OS Analogy

Polymorphic Intelligence maps AI orchestration primitives to classic Operating System subsystems:

| OS Concept | Project Component | Implementation |
|---|---|---|
| **Device Drivers** | Model Adapters | `backend/adapters/local_ollama.py` (`phi3:mini`, `llama3.2:3b`) & `backend/adapters/cloud_llms.py` (Groq `openai/gpt-oss-120b`, OpenRouter `openrouter/free`, OpenAI, Gemini, Anthropic, NVIDIA NIM, Z.AI). |
| **Scheduler** | Kernel Router | `backend/core/router.py` arbitrates Local vs. Cloud using complexity $C$, dynamic $\theta_{\text{route}}$, privacy lock, and borderline Thompson Sampling. |
| **Memory & Resource Manager** | Preprocessor & Registry | `backend/core/preprocessor.py` enforces token limits (`8192`); `backend/core/registry.py` monitors CPU/RAM via `psutil` and probes live Ollama tags (10s TTL cache). |
| **Security & Permissions** | Privacy Guard | `backend/core/privacy_guard.py` combines regex patterns with offline Microsoft Presidio + spaCy `en_core_web_sm`. |
| **Interrupt Handling** | Output Validator & Fallback | `backend/core/synthesizer.py` validates non-empty text, balanced code fences, JSON, and Python AST, executing privacy-safe fallback rules. |
| **Task Dispatcher** | Capability Map & Recommender | `backend/core/recommender.py` + `backend/config/capability_map.json` (80 tools across 11 subjects and 13 domains). |
| **System Monitor & Audit Log** | Telemetry DB & Dashboard | `backend/db/` (`ExecutionLog`, `SystemState`, `BanditPosterior`) + `RoutingInspector.jsx` & `AnalyticsView.jsx`. |

---

## 4. End-to-End Request Pipeline

```
User Prompt (React Console)
   │
   ▼
[Step 1] Ingress (POST /api/query)
   │
   ▼
[Step 2] Preprocess & Buffer Guard (NFKC normalize, token count, SHA-256 hash)
   │
   ▼
[Step 3] Local Privacy Guard (Regex + Presidio/spaCy NER → sensitive, entities, redacted_text)
   │
   ▼
[Step 4] 5-Feature Complexity Estimator (L, R, K, S, D → C ∈ [0, 1])
   │
   ├──► [Task Classifier] handled == False? (UNSUPPORTED media / FILE_OUTPUT / OUT_OF_CONTEXT)
   │         │
   │         └──► recommend_tool(subject, domain, sensitive)
   │                 ├── sensitive == True  → "Stay on-device" (no external tools)
   │                 └── sensitive == False → capability_map or Beta learned ranking
   │
   ▼ (handled == True)
[Step 5] Registry & Load Check (Ollama health + Cloud keys + psutil local_load)
   │
   ▼
[Step 6] Kernel Arbitration (Privacy Lock vs. Manual Override vs. C ≤ θ_effective vs. Bandit)
   │
   ▼
[Step 7] Model Execution & Output Validation
   │         ├── Non-sensitive local failure → Auto-escalate to Cloud LLM
   │         ├── Sensitive local failure     → Retry larger local model (llama3.2:3b)
   │         │                                 else return best local answer (low_confidence=True)
   │         └── Sensitive + explicit consent→ Mask PII ([NAME], [EMAIL], [PHONE]...) → Cloud
   │
   ▼
[Step 8–9] Cost/Savings Accounting & Anonymized Persistence (SHA-256 only, no raw prompt)
   │
   ▼
[Step 10] Feedback Loop (POST /api/feedback & POST /api/suggestion-feedback)
```

---

## 5. Core Algorithms & Policies

### 5.1 Composite Complexity Score (`backend/core/complexity.py`)
$$C = 0.20 \cdot L + 0.25 \cdot R + 0.20 \cdot K + 0.20 \cdot S + 0.15 \cdot D$$

| Feature | Meaning |
|---|---|
| **$L$ (0.20)** | Normalized token length (`log1p(tokens) / log1p(250)`). |
| **$R$ (0.25)** | Reasoning depth based on distinct cues (`design`, `architect`, `optimize`, `prove`, `derive`, `analyze`, `debug`, `compare`, etc.). |
| **$K$ (0.20)** | Code and math syntax presence (fenced code blocks, `def`/`class`/`SELECT`, math operators, Big-$O$). |
| **$S$ (0.20)** | Sub-tasks and constraints (bulleted/numbered requirements, clauses, SLA/latency/schema constraints). |
| **$D$ (0.15)** | Domain specialization (distributed systems, consensus, Redis, Raft, CRDTs, cryptography, SQL indexing, etc.). |

### 5.2 Dynamic Routing Threshold (`backend/core/router.py`)
$$\theta_{\text{effective}} = \text{clip}\big(\theta_{\text{base}} + 0.08 \cdot \text{cost\_pressure} - 0.08 \cdot \text{local\_load},\; 0.25,\; 0.85\big)$$
- Default $\theta_{\text{base}} = 0.55$, clamped to $[0.25, 0.85]$.
- High host load (`local_load`) lowers $\theta_{\text{effective}}$ to offload traffic to Cloud; higher `cost_pressure` raises $\theta_{\text{effective}}$ to retain more queries locally.
- In the borderline zone ($|C - \theta_{\text{effective}}| < 0.08$), once posterior observations accumulate, **Thompson Sampling** samples from `Beta(α, β)` arms per complexity bucket (`low`, `borderline`, `high`).

### 5.3 Hybrid Privacy Guard (`backend/core/privacy_guard.py`)
- **Regex Rules:** `EMAIL`, `PHONE`, `API_KEY` (`sk-...`, `AIza...`, `ghp_...`, `AKIA...`, `Bearer ...`, assignments), `PASSWORD`, `AADHAAR`, `PAN`, `PRIVATE_KEY`, and `CONFIDENTIAL_TAG`.
- **NER Layer:** Offline Microsoft Presidio `AnalyzerEngine` (`UrlRecognizer` disabled to prevent external `tldextract` requests) using spaCy `en_core_web_sm`, with direct spaCy + contextual proper-name fallbacks for `PERSON`, `LOCATION`, and `ORGANIZATION`.
- **Measured Accuracy on `backend/eval/dataset.jsonl` (40 PII, 160 non-PII):** `Precision = 0.976`, `Recall = 1.000` (`TP=40, FP=1, TN=159, FN=0`).

### 5.4 Privacy-Safe Fallback Rules (`backend/core/synthesizer.py`)
1. **Non-sensitive + Local validation failure:** Automatically escalates to Cloud LLM (`fallback_triggered = True`).
2. **Sensitive + Local validation failure:** **Never calls Cloud.** Retries once on `llama3.2:3b` (larger/fallback local model); if validation still fails, returns the best local output with `low_confidence = True` and `"Stayed local: sensitive data"` in the routing rationale.
3. **Sensitive + Explicit user opt-in (`allow_redacted_cloud_consent=True`):** Masks PII locally as `[NAME]`, `[EMAIL]`, `[PHONE]`, `[LOCATION]`, `[ORGANIZATION]`, `[API_KEY]`, `[AADHAAR]`, `[PAN]`, etc., logs `consent_given = True`, and dispatches only the redacted text.

### 5.5 Capability Map & Learned Tool Re-Ranking (`backend/core/recommender.py`)
- **Catalog:** `backend/config/capability_map.json` defines **80 tools** across **11 subjects** (`coding`, `finance`, `business`, `math`, `science`, `legal`, `medical`, `writing`, `data-analysis`, `education`, `general`) and **13 domains** (`spreadsheet`, `word document`, `presentation`, `theory/explanation`, `code`, `diagram`, `email/letter`, `report`, `analysis`, `image`, `video`, `audio`, `automation`).
- **Resolution Order:** `subject_overrides[subject][domain]` → `domain_defaults[domain]` → `media_domains[domain]` → `fallback` (`chatgpt`, `claude`, `gemini`).
- **Privacy Lock:** If `sensitive == True`, `recommend_tool()` returns `Stay on-device` (`source: "privacy_rule"`, `alternatives: []`).
- **Learned Re-Ranking:** Once a `(subject, domain, tool)` combination accumulates `>= 10` suggestion ratings (`Good suggestion` / `Bad suggestion`) in `ExecutionLog`, tools are ranked by $\frac{1 + \text{good}}{2 + \text{good} + \text{bad}}$ and tagged `source: "learned"` with the rating count.

---

## 6. Frontend Product Experience (`frontend/`)

Built in **plain React + pure CSS** (no external UI or CSS component libraries) with **Instrument Sans** (UI) and **JetBrains Mono** (metrics/code), using a high-contrast warm light theme (`Local = green`, `Cloud = indigo`, `Protected = amber`):

- **Slim Header (`App.jsx`):** Brand title + tagline (*"Local when it can. Cloud when it should."*), `Console | Analytics` tabs, active DB badge, and accessible **Strict privacy** toggle switch (`role="switch"`).
- **Console Tab (60% / 40% Split):**
  - **Left (`PromptConsole.jsx`):** Scrollable chat feed displaying verbatim model replies (`MarkdownRenderer.jsx`), clickable assistant cards with **Helpful / Needs cloud** rating buttons, *"Can't do this one here"* handoff card (with Subject/Domain chips, Best tool, Also consider list, `"Suggestions last verified Dec 2026"`, and **Good suggestion / Bad suggestion** buttons), plus a sticky composer with 3 preset chips.
  - **Right (`RoutingInspector.jsx`):** Top-to-bottom 5-part inspector: (1) One-line verdict (`Ran on your device`, `Sent to the cloud`, or `Stayed local: sensitive data`) + plain-English reason, (2) `C` vs. $\theta$ lane meter, (3) Time / Tokens / `₹` saved tiles, (4) 5 feature bars (`Length`, `Reasoning`, `Code / math`, `Constraints`, `Domain`), (5) 5-step vertical pipeline stepper.
- **Analytics Tab (`AnalyticsView.jsx`):** 4 KPI cards (Total queries, Local vs. cloud split bar, Money saved in `₹`, Sensitive prompts protected) + read-only Request History table (`ID`, `Prompt`, `C / θ`, `Route`, `Latency`, `Saved`, `Rating`).

---

## 7. Backend API & Persistence Schema

### Endpoints (`backend/api/routes.py`)
| Method & Path | Purpose |
|---|---|
| `GET /` | Serves compiled `frontend/dist/index.html` with `Cache-Control: no-store`. |
| `GET /health` | Liveness check returning status and active DB backend (`postgresql` or `sqlite`). |
| `POST /api/query` | Executes the 10-step routing pipeline (or handoff recommender when `handled == False`). |
| `POST /api/feedback` | Records `+1`/`-1` answer rating, updates Thompson Sampling arm, and recalibrates $\theta_{\text{base}}$. |
| `POST /api/suggestion-feedback` | Records `+1`/`-1` tool suggestion rating for learned re-ranking. |
| `GET /api/telemetry` | Returns aggregate KPIs, active thresholds, `BanditPosterior` arms, `psutil` stats, and recent logs. |
| `GET /api/models` | Returns live Ollama tags, configured cloud providers, masked endpoints, and hardware metrics. |
| `GET \| POST /api/benchmark` | Runs the fast in-memory 200-prompt routing simulation across 5 baselines. |

### Database Tables (`backend/db/models.py`)
- **`execution_logs`:** `id`, `created_at`, `session_id`, `prompt_sha256` (no raw prompt text stored), `token_count_in`, `token_count_out`, `feature_vector`, `complexity_score`, `theta_route`, `is_sensitive`, `strict_privacy`, `privacy_entities`, `selected_model`, `tier`, `routing_reason`, `fallback_triggered`, `validation_passed`, `low_confidence`, `consent_given`, `latency_ms`, `cost_usd`, `cost_inr`, `estimated_savings_usd`, `estimated_savings_inr`, `user_rating`, `override_model`, `task_subject`, `task_domain`, `handled`, `handoff_reason`, `recommended_tool_id`, `suggestion_rating`.
- **`system_state`:** Singleton row storing calibrated `theta_route` (`0.55` default) and `total_feedback_count`.
- **`bandit_posteriors`:** Stores `(bucket, route_tier, alpha, beta)` per complexity bucket.

---

## 8. Verification, Testing & Live Benchmark Results

### Automated Verification
- **Pytest Suite (`backend/tests/test_kernel.py` + `backend/tests/test_recommender.py`):** **11 passed in 9.56s**
  - Covers buffer limits, 20 PII + 20 non-PII NER precision/recall, 5-feature scoring & dynamic $\theta$, zero cloud calls on sensitive fallback (`call_count == 0`), consented redaction logging, capability map integrity, unknown fallback, media `UNSUPPORTED` handoffs, and Beta learned re-ranking after 10 ratings.
- **Frontend Production Build (`npm.cmd run build`):** **35 modules transformed, built in 3.47s** (`dist/index.html`, CSS, JS).

### Live Multi-System Benchmark (`backend/eval/run_live_benchmark.py --limit 10`)
Executed against live **Ollama (`phi3:mini`)** and **Groq (`openai/gpt-oss-120b`)** over a stratified 10-prompt subset of the 200-prompt [dataset.jsonl](file:///C:/Users/srish/.gemini/antigravity/scratch/polymorphic-intelligence/backend/eval/dataset.jsonl) (excluding PII prompts from the cloud LLM-as-judge and judging them locally):

| System | Cost Saved (%) | Avg Latency (ms) | p95 Latency (ms) | Routing Acc (%) | Quality Parity (1–5 / %) | Privacy Leak Rate (%) | Fallback Rate (%) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `always-cloud` | 0.0% | 2809.5 | 7235.6 | 20.0% | 4.9 (100.0%) | 100.0% | 0.0% |
| `always-local` | 100.0% | 28222.6 | 88155.0 | 80.0% | 4.0 (81.6%) | 0.0% | 0.0% |
| `random` | 59.9% | 18241.4 | 68719.6 | 60.0% | 4.4 (89.8%) | 0.0% | 0.0% |
| `static-threshold` | 63.6% | 20107.7 | 68719.6 | 90.0% | 4.4 (89.8%) | 0.0% | 0.0% |
| **`polymorphic-intelligence`** | **57.2%** | **20272.5** | **68719.6** | **80.0%** | **4.7 (95.9%)** | **0.0%** | **10.0%** |

- **Observed Hardware Latency:** `phi3:mini` averaged `25064.3 ms` uncapped across 33 invocations during the benchmark (reduced to `~11.6 s` with `num_predict=180` and `keep_alive="15m"`), compared to `4083.1 ms` on Groq `openai/gpt-oss-120b`.

---

## 9. Deployment & Operations

- **Single-Port Serving:** FastAPI serves both the compiled React SPA (`/`) and REST endpoints (`/api/*`) on `http://127.0.0.1:8000/`.
- **Environment Configuration (`.env`):** Supports `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY` (auto-detecting `AQ.` Vertex Express vs. `AIza` AI Studio keys), `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `NVIDIA_API_KEY`, `ZAI_API_KEY`, `OLLAMA_BASE_URL`, `DATABASE_URL`, and `USD_TO_INR`.
- **Database Resilience:** Connects to PostgreSQL 16 (`docker-compose.yml` or hosted Postgres) when reachable; automatically falls back to `polymorphic_fallback.db` (async SQLite) when offline.

---

## 10. Known Limitations & Next Roadmap

1. **CPU Inference Speed:** Running 3.8B `phi3:mini` on CPU yields ~11–25s responses; pulling a smaller `1B–1.5B` model (`llama3.2:1b` or `qwen2.5:1.5b`) or running on GPU cuts local latency significantly.
2. **Full 200-Prompt Live Run:** Only the stratified `--limit 10` live run has been executed so far; running `run_live_benchmark.py` without `--limit` will populate full 200-prompt metrics in `results.csv` / `results.md`.
3. **Learned Complexity Classifier (Stage 2):** Replacing fixed `(0.20, 0.25, 0.20, 0.20, 0.15)` feature weights with a periodic scikit-learn classifier trained on `ExecutionLog` data will improve short-but-hard prompt routing.
4. **Streaming & Multi-Turn Memory:** Adding SSE token streaming and multi-turn conversation context is planned for the next release.
