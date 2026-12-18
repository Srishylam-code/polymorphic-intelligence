"""FastAPI entrypoint for Polymorphic Intelligence OS Kernel."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router as api_router
from backend.core.privacy_guard import _load_ner_backend
from backend.core.recommender import init_capability_map
from backend.db.database import close_db, get_active_db_backend, init_db

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
FRONTEND_ASSETS_DIR = FRONTEND_DIST_DIR / "assets"
FRONTEND_INDEX_FILE = FRONTEND_DIST_DIR / "index.html"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Load/validate capability map, warm NER, and initialize database on startup."""
    init_capability_map()
    _load_ner_backend()
    await init_db()
    yield
    await close_db()


app = FastAPI(
    title="Polymorphic Intelligence OS Kernel",
    description="Context-Driven Model Selection & Autonomous Decision Synthesis",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")

if FRONTEND_ASSETS_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_ASSETS_DIR)), name="assets")


@app.get("/")
async def root():
    """Serve the compiled React dashboard on port 8000, or JSON status if unbuilt."""
    if FRONTEND_INDEX_FILE.is_file():
        return FileResponse(
            str(FRONTEND_INDEX_FILE),
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
            },
        )
    return {
        "service": "Polymorphic Intelligence OS Kernel",
        "status": "running",
        "db_backend": get_active_db_backend(),
        "endpoints": {
            "docs": "/docs",
            "health": "/health",
            "query": "POST /api/query",
            "feedback": "POST /api/feedback",
            "telemetry": "GET /api/telemetry",
            "models": "GET /api/models",
        },
        "note": "Run `npm run build` in frontend/ to serve the UI on this same port.",
    }


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok", "db_backend": get_active_db_backend()}
