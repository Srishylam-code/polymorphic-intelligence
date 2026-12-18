# Polymorphic Intelligence

**An Operating System Architecture for Context-Driven Model Selection & Autonomous Decision Synthesis**

Polymorphic Intelligence is a privacy-first AI routing middleware kernel and full-stack web application built with **FastAPI**, **React 18**, **Ollama**, and **PostgreSQL / SQLite**. Instead of sending every prompt—from a simple date format change to a distributed architecture specification—to one external Cloud LLM, it inspects each request locally, routes simple or sensitive prompts on-device at `₹0` API cost, escalates complex clean queries safely, hands off specialized non-chat tasks across **85 cataloged tools**, explains every decision live, and calibrates its routing policy from user feedback.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the 10-step middleware design and [PRODUCT_DOCUMENT.md](./PRODUCT_DOCUMENT.md) for the complete system report.

---

## Core Capabilities

- **10-Step OS Kernel Pipeline:** Ingress, buffer check (`<= 8,192` tokens), local privacy scan, 5-feature complexity estimation ($C \in [0, 1]$), live hardware/endpoint registry check (`psutil` + Ollama health), threshold & Thompson Sampling arbitration, syntax/AST validation, explainable telemetry, anonymized logging, and closed-loop learning.
- **Hybrid Privacy Guard & Safe Fallback:** Combines deterministic regex (`EMAIL`, `PHONE`, `API_KEY`, `PASSWORD`, `AADHAAR`, `PAN`) with offline **Microsoft Presidio + spaCy (`en_core_web_sm`)** NER (`Precision 0.976`, `Recall 1.000` on the 200-prompt evaluation dataset). Sensitive prompts are hard-locked on-device—**even during fallback** (retrying `llama3.2:3b` locally, never calling external cloud APIs unless explicit redacted consent is given).
- **85 Cataloged Tools & 82 Specialized Task Routes:** Detects tasks beyond single-turn text chat (`FILE_OUTPUT`, `UNSUPPORTED`, `TOO_HARD`, `OUT_OF_CONTEXT`, `VALIDATION_FAILED`)—such as `.pptx` decks (**Gamma**), `.xlsx` financial models (**Claude for Excel**), `.pdf` creation/Q&A (**Adobe Acrobat AI Assistant**, **ChatPDF**), images/video/audio (**Midjourney**, **Sora**, **ElevenLabs**), and specialized assistants/coding agents (**DeepSeek**, **Ollama**, **Perplexity**, **Claude Code**, **Cursor**, **n8n**)—offering one-click **Copy Tailored Prompt** specs and Beta learned re-ranking after `10` user votes.
- **Zero Stored Conversations:** Raw prompts and model replies are never written to the database; `execution_logs` records only `SHA-256` prompt hashes, numeric feature vectors, detected entity types, latency, cost/savings (`₹` and `$`), and feedback ratings.
- **Frontend Experience (Plain React + CSS):**
  - **Editorial Brutalism Landing Page:** Single-scrolling technical overview (`#F1EFE8` / `#0B0B0B` / `#FF4B1F`) with reusable complexity-vs-cutoff gauge.
  - **Interactive Prompt Console:** Real-time chat stream, **Stop** cancellation button (`AbortController`), Strict Privacy toggle, 3 quick presets, and **Copy prompt** handoff cards.
  - **Collapsible Routing Inspector:** 70/30 desktop split (collapsing to a `24px` rail via button or `"i"` key, persisted in `localStorage`) and a `< 900px` mobile bottom sheet showing verdict, lane meter, tiles, feature breakdown, and execution pipeline.
  - **Analytics View:** Live KPIs (`Total queries`, `Local vs cloud split`, `Money saved`, `Sensitive prompts protected`) and anonymized request ledger.

---

## Preliminary Live Benchmark (`10`-Prompt Subset)

Measured via [`backend/eval/run_live_benchmark.py`](./backend/eval/run_live_benchmark.py) on live **Ollama (`phi3:mini`)** and **Groq (`openai/gpt-oss-120b`)** (full `200`-prompt live run across [`backend/eval/dataset.jsonl`](./backend/eval/dataset.jsonl) is pending):

| System | Cost Saved (%) | Avg Latency (ms) | Routing Acc (%) | Quality Parity | Privacy Leak Rate (%) |
|---|---:|---:|---:|---:|---:|
| `always-cloud` | 0.0% | 2809.5 | 20.0% | 4.9 / 5 (100.0%) | 100.0% |
| `always-local` | 100.0% | 28222.6 | 80.0% | 4.0 / 5 (81.6%) | 0.0% |
| `random` | 59.9% | 18241.4 | 60.0% | 4.4 / 5 (89.8%) | 0.0% |
| `static-threshold` | 63.6% | 20107.7 | 90.0% | 4.4 / 5 (89.8%) | 0.0% |
| **`polymorphic-intelligence`** | **57.2%** | **20272.5** | **80.0%** | **4.7 / 5 (95.9%)** | **0.0%** |

---

## Project Structure

```text
polymorphic-intelligence/
├── ARCHITECTURE.md
├── PRODUCT_DOCUMENT.md
├── .env.example
├── docker-compose.yml              # PostgreSQL 16 service (polymorphic_db)
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── main.py                     # FastAPI entrypoint, CORS, SPA serving, DB init
│   ├── adapters/                   # Ollama (phi3:mini, llama3.2:3b) & Cloud LLM clients
│   ├── api/                        # /api/query, /api/feedback, /api/suggestion-feedback, /api/telemetry, /api/models, /api/benchmark
│   ├── config/                     # capability_map.json (85 tools, 82 task routes)
│   ├── core/                       # Preprocessor, Privacy Guard, Complexity, Registry, Router, Synthesizer, Recommender
│   ├── db/                         # Async SQLAlchemy ORM (PostgreSQL + SQLite fallback) & feedback calibration
│   ├── eval/                       # 200-prompt dataset.jsonl, fast benchmark & live benchmark runner
│   └── tests/                      # Pytest suite (test_kernel.py, test_recommender.py)
└── frontend/                       # Vite + React 18 + custom CSS SPA
```

---

## 1. Local SLM Setup (Ollama)

1. Install [Ollama](https://ollama.com/download) and start the local service:
   ```bash
   ollama serve
   ```
2. Pull the local weights:
   ```bash
   ollama pull phi3:mini
   ollama pull llama3.2:3b
   ```
   > **Offline / Mock Mode:** If Ollama is stopped or cloud API keys are left blank, both adapters fall back cleanly to deterministic mock responses so you can still test the full routing pipeline immediately.

---

## 2. Environment & Database Configuration

1. Copy `.env.example` to `.env` and fill in any Cloud LLM keys you want to use (Groq, Gemini, OpenRouter, OpenAI, Anthropic):
   ```bash
   cp .env.example .env
   ```
2. *(Optional)* Start **PostgreSQL 16** via Docker Compose:
   ```bash
   docker compose up -d
   ```
   > If PostgreSQL is offline, FastAPI automatically falls back to local async SQLite (`polymorphic_fallback.db`).

---

## 3. Build & Run on a Single Port (Recommended)

Build the React bundle once, then start FastAPI—it serves both the UI and `/api/*` endpoints at `http://127.0.0.1:8000/`:

```powershell
# 1. Build frontend
cd frontend
npm install
npm run build
cd ..

# 2. Setup Python virtual environment & spaCy NER model
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
python -m spacy download en_core_web_sm

# 3. Start single-port server
uvicorn backend.main:app --reload --port 8000
```

*(On Windows PowerShell with script execution restrictions, run `npm.cmd install` / `npm.cmd run build` and `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000`.)*

Open `http://127.0.0.1:8000/` in your browser (API docs at `http://127.0.0.1:8000/docs`).

---

## 4. Automated Verification

Run all **13 kernel & recommender tests**:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\ -v
```

Verify the production frontend build:

```powershell
cd frontend
npm.cmd run build
```
