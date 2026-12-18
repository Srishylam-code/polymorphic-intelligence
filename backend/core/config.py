"""Kernel configuration, pricing tables, and shared response schemas."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application and OS kernel configuration loaded from environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    DATABASE_URL: str = (
        "postgresql+asyncpg://polymorphic:polymorphic_pass@localhost:5432/polymorphic_db"
    )
    SQLITE_FALLBACK_URL: str = "sqlite+aiosqlite:///./polymorphic_fallback.db"

    # Local SLM (Ollama)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    LOCAL_PRIMARY_MODEL: str = "phi3:mini"
    LOCAL_FALLBACK_MODEL: str = "llama3.2:3b"

    # Cloud LLMs
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    NVIDIA_API_KEY: str = ""
    ZAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    DEFAULT_CLOUD_PROVIDER: Literal[
        "groq", "openrouter", "nvidia", "zai", "gemini", "openai", "anthropic"
    ] = "groq"
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    OPENROUTER_MODEL: str = "openrouter/free"
    NVIDIA_MODEL: str = "minimaxai/minimax-m3.1-flash"
    ZAI_MODEL: str = "glm-4.5-air"
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_MODEL: str = "gpt-4o-mini"
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-latest"

    # Routing & Buffer Limits
    DEFAULT_THETA_ROUTE: float = 0.55
    THETA_MIN: float = 0.25
    THETA_MAX: float = 0.85
    COST_PRESSURE_WEIGHT_A: float = 0.08
    LOCAL_LOAD_WEIGHT_B: float = 0.08
    BORDERLINE_DELTA: float = 0.08
    DEFAULT_COST_PRESSURE: float = 0.0
    MAX_PROMPT_TOKENS: int = 8192
    LOCAL_MAX_TOKENS: int = 4096
    USD_TO_INR: float = 84.50


settings = Settings()


# Pricing per 1,000,000 tokens in USD: (input_per_1m, output_per_1m)
MODEL_PRICING_USD_PER_1M: dict[str, tuple[float, float]] = {
    # Local SLMs — zero marginal API cost
    "phi3:mini": (0.0, 0.0),
    "llama3.2:3b": (0.0, 0.0),
    "local-slm": (0.0, 0.0),
    # Cloud LLMs
    "openai/gpt-oss-120b": (0.15, 0.75),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "openrouter/free": (0.0, 0.0),
    "meta-llama/llama-3.3-70b-instruct:free": (0.20, 0.60),
    "minimaxai/minimax-m3.1-flash": (0.20, 0.60),
    "glm-4.5-air": (0.10, 0.30),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-3-5-sonnet-latest": (3.00, 15.00),
}

# Baseline reference cloud model used to compute counterfactual savings for Local SLM runs
BASELINE_CLOUD_MODEL = "claude-3-5-sonnet-latest"


def calculate_cost(
    model_name: str,
    tokens_in: int,
    tokens_out: int,
    usd_to_inr: float | None = None,
) -> tuple[float, float]:
    """Return (cost_usd, cost_inr) for a model invocation."""
    rate_in, rate_out = MODEL_PRICING_USD_PER_1M.get(model_name, (0.30, 1.20))
    cost_usd = (tokens_in / 1_000_000.0) * rate_in + (tokens_out / 1_000_000.0) * rate_out
    fx = usd_to_inr if usd_to_inr is not None else settings.USD_TO_INR
    cost_inr = cost_usd * fx
    return round(cost_usd, 6), round(cost_inr, 4)


def estimate_counterfactual_cloud_cost(
    tokens_in: int,
    tokens_out: int,
    reference_model: str = BASELINE_CLOUD_MODEL,
) -> tuple[float, float]:
    """Compute what a local execution would have cost on a cloud baseline model."""
    return calculate_cost(reference_model, tokens_in, tokens_out)


class ModelResponse(BaseModel):
    """Unified inference response returned by both local and cloud adapters."""

    text: str = Field(..., description="Generated completion text")
    model_name: str = Field(..., description="Exact model identifier used")
    tier: Literal["local_slm", "cloud_llm"] = Field(..., description="Compute tier")
    tokens_in: int = Field(..., ge=0)
    tokens_out: int = Field(..., ge=0)
    latency_ms: float = Field(..., ge=0.0)
    cost_usd: float = Field(..., ge=0.0)
    cost_inr: float = Field(..., ge=0.0)
    is_mock: bool = Field(
        default=False,
        description="True when served via graceful fallback mock instead of live endpoint",
    )
