# Polymorphic Intelligence

**An Operating System Architecture for Context-Driven Model Selection & Autonomous Decision Synthesis**

Polymorphic Intelligence is a full-stack OS middleware kernel and telemetry console that dynamically routes prompts between **Local Small Language Models (SLMs)** (`phi3:mini` / `llama3.2:3b` via Ollama at `₹0` marginal cost) and **Cloud Large Language Models** (Gemini, OpenAI, Anthropic) based on deterministic privacy scanning, composite complexity scoring ($C$ vs. $\theta_{\text{route}}$), output syntax validation with automatic fallback escalation, and closed-loop threshold recalibration.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the complete 10-step OS middleware specification.

---

## Project Structure

```text
polymorphic-intelligence/
├── ARCHITECTURE.md
├── .env.example
├── docker-compose.yml              # PostgreSQL 16 service (polymorphic_db)
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── main.py                     # FastAPI entrypoint, CORS, DB startup
│   ├── core/                       # Steps 2–7 kernel modules
│   ├── adapters/                   # Ollama local SLM & Cloud LLM adapters
│   ├── db/                         # Async SQLAlchemy (PostgreSQL + SQLite fallback) & Step 10 feedback loop
│   ├── api/                        # /api/query, /api/feedback, /api/telemetry, /api/models
│   └── tests/                      # Pytest suite (test_kernel.py)
└── frontend/                       # Vite + React + Tailwind CSS dashboard
```

---

## 1. Prerequisites & Local SLM Setup (Ollama)

1. Install [Ollama](https://ollama.com/download) and start the daemon:
   ```bash
   ollama serve
   ```
2. Pull the local SLM weights (`phi3:mini` primary and optional `llama3.2:3b` fallback):
   ```bash
   ollama pull phi3:mini
   ollama pull llama3.2:3b
   ```
   > **Offline / Mock Mode:** If Ollama is not running or cloud API keys are omitted, both adapters automatically use deterministic graceful mock fallbacks so you can still test and demo the full 10-step kernel pipeline.

---

## 2. Environment & Database Configuration

1. Copy `.env.example` to `.env` and add any Cloud LLM keys you wish to use:
   ```bash
   cp .env.example .env
   ```
   ```env
   GEMINI_API_KEY=your_key_here
   OPENAI_API_KEY=
   ANTHROPIC_API_KEY=
   DEFAULT_CLOUD_PROVIDER=gemini
   ```
2. *(Optional)* Start **PostgreSQL 16** via Docker Compose:
   ```bash
   docker compose up -d
   ```
   > If PostgreSQL is offline, the kernel automatically falls back to local async SQLite (`polymorphic_fallback.db`) on startup.

---

## 3. Running on a Single Port (Recommended)

Build the React frontend once, then run **only FastAPI**—it serves both the UI and the `/api/*` endpoints on `http://127.0.0.1:8000/`:

```bash
cd frontend
npm install
npm run build
cd ..

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r backend/requirements.txt
python -m spacy download en_core_web_sm
uvicorn backend.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000/` in your browser (Swagger API docs at `http://127.0.0.1:8000/docs`).

---

## 4. Development Mode (Two Ports with Hot Reload)

If you want Vite hot-module reloading while editing the UI, run the backend on `:8000` and start Vite in a second terminal (`http://localhost:5173`, proxying `/api/*` to `:8000`):

```bash
cd frontend
npm run dev
```
*(On Windows PowerShell with restricted script policies, use `npm.cmd install`, `npm.cmd run build`, and `npm.cmd run dev`.)*

---

## 5. Verification Tests

Run the kernel pytest suite from the repository root:

```bash
pytest backend/tests/ -v
```

Verify the frontend production bundle:

```bash
cd frontend
npm run build
```
