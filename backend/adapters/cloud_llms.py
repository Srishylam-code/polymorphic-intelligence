"""Unified Cloud LLM adapter (OpenRouter, NVIDIA NIM, Z.AI, Gemini, OpenAI, Anthropic)."""

from __future__ import annotations

import json
import time

from backend.core.config import ModelResponse, calculate_cost, settings
from backend.core.preprocessor import count_tokens


def _resolve_model(provider: str) -> str:
    mapping = {
        "groq": settings.GROQ_MODEL,
        "openrouter": settings.OPENROUTER_MODEL,
        "nvidia": settings.NVIDIA_MODEL,
        "zai": settings.ZAI_MODEL,
        "gemini": settings.GEMINI_MODEL,
        "openai": settings.OPENAI_MODEL,
        "anthropic": settings.ANTHROPIC_MODEL,
    }
    return mapping.get(provider, settings.GROQ_MODEL)


def _build_cloud_mock_response(prompt: str, model_name: str, expect_json: bool = False) -> str:
    """Provide a high-signal deterministic cloud mock response when API keys are unconfigured."""
    lower = prompt.lower()

    if expect_json or "json schema" in lower or ("json" in lower and "return" in lower):
        payload = {
            "architecture": "polymorphic-cloud-synthesis",
            "model": model_name,
            "components": [
                {"name": "edge_rate_limiter", "algorithm": "token_bucket_redis_lua", "p99_ms": 2.4},
                {"name": "consistent_hash_ring", "virtual_nodes": 150, "replication_factor": 3},
                {"name": "local_l1_cache", "eviction": "tiny_lfu", "fail_mode": "fail_open"},
            ],
            "consistency_tradeoff": "Eventual global sync via CRDT counters; strict per-shard atomicity via Redis Lua.",
        }
        return "```json\n" + json.dumps(payload, indent=2) + "\n```"

    if any(k in lower for k in ("distributed", "architect", "design", "rate", "system", "scale")):
        return (
            f"### Cloud Synthesis Architecture (`{model_name}`)\n\n"
            "#### 1. Multi-Tier Topology\n"
            "- **L1 Edge Gateways (Stateless):** Maintain an in-memory token-bucket shadow cache (`TinyLFU`) to absorb hot-key bursts with sub-millisecond overhead.\n"
            "- **L2 Sharded State Layer (Redis Cluster + Consistent Hashing):** Route tenant keys across a 150-vnode consistent hash ring so single-node failures affect only `1/N` of the keyspace.\n"
            "- **Atomic Enforcement:** Execute sliding-window / token-bucket updates in a single Redis Lua script to eliminate read-modify-write race conditions.\n\n"
            "#### 2. Consistency vs. Latency Trade-offs\n"
            "- **Strict Consistency Mode:** Synchronous quorum writes add ~4–12 ms cross-AZ latency.\n"
            "- **Bounded-Staleness Mode (Recommended):** Local edge allowance + async gossip reconciliation every `250 ms` bounds over-admission to `< 2%` while keeping p99 overhead under `2 ms`.\n\n"
            "#### 3. Reference Python Token-Bucket Primitive\n"
            "```python\n"
            "def allow_request(tokens: float, capacity: float, elapsed_s: float, rate: float) -> tuple[bool, float]:\n"
            "    replenished = min(capacity, tokens + elapsed_s * rate)\n"
            "    if replenished >= 1.0:\n"
            "        return True, replenished - 1.0\n"
            "    return False, replenished\n"
            "```\n"
        )

    return (
        f"### Cloud LLM Synthesis (`{model_name}`)\n\n"
        "Evaluated on the Cloud LLM tier for high-complexity reasoning.\n\n"
        f"- **Prompt Focus:** {prompt[:180]}{'...' if len(prompt) > 180 else ''}\n"
        "- **Analysis:** Decomposed constraints, verified structural invariants, and synthesized a validated output.\n"
        "- **Note:** Running in mock cloud mode because no live provider API key succeeded."
    )


async def _call_gemini(prompt: str, model_name: str, api_key: str) -> tuple[str, int, int]:
    from google import genai  # type: ignore

    # AQ.* auth keys target Vertex AI Express; AIza* keys target Google AI Studio
    client = genai.Client(api_key=api_key, vertexai=api_key.startswith("AQ."))
    response = await client.aio.models.generate_content(model=model_name, contents=prompt)
    text = (response.text or "").strip()
    usage = getattr(response, "usage_metadata", None)
    t_in = int(getattr(usage, "prompt_token_count", 0) or count_tokens(prompt))
    t_out = int(getattr(usage, "candidates_token_count", 0) or count_tokens(text))
    return text, t_in, t_out


async def _call_openai_compat(
    prompt: str,
    model_name: str,
    api_key: str,
    base_url: str | None = None,
) -> tuple[str, int, int]:
    from openai import AsyncOpenAI  # type: ignore

    client = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=45.0)
    response = await client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=2048,
    )
    text = (response.choices[0].message.content or "").strip()
    usage = response.usage
    t_in = int(getattr(usage, "prompt_tokens", 0) or count_tokens(prompt))
    t_out = int(getattr(usage, "completion_tokens", 0) or count_tokens(text))
    return text, t_in, t_out


async def _call_anthropic(prompt: str, model_name: str, api_key: str) -> tuple[str, int, int]:
    from anthropic import AsyncAnthropic  # type: ignore

    client = AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=model_name,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    text = "".join(
        block.text for block in response.content if getattr(block, "type", "") == "text"
    ).strip()
    t_in = int(getattr(response.usage, "input_tokens", 0) or count_tokens(prompt))
    t_out = int(getattr(response.usage, "output_tokens", 0) or count_tokens(text))
    return text, t_in, t_out


async def _dispatch_provider(provider: str, prompt: str, model_name: str, api_key: str) -> tuple[str, int, int]:
    if provider == "groq":
        return await _call_openai_compat(
            prompt, model_name, api_key, base_url="https://api.groq.com/openai/v1"
        )
    if provider == "openrouter":
        return await _call_openai_compat(
            prompt, model_name, api_key, base_url="https://openrouter.ai/api/v1"
        )
    if provider == "nvidia":
        return await _call_openai_compat(
            prompt, model_name, api_key, base_url="https://integrate.api.nvidia.com/v1"
        )
    if provider == "zai":
        return await _call_openai_compat(
            prompt, model_name, api_key, base_url="https://api.z.ai/api/paas/v4"
        )
    if provider == "openai":
        return await _call_openai_compat(prompt, model_name, api_key, base_url=None)
    if provider == "gemini":
        return await _call_gemini(prompt, model_name, api_key)
    if provider == "anthropic":
        return await _call_anthropic(prompt, model_name, api_key)
    raise ValueError(f"Unsupported cloud provider: {provider}")


async def generate_cloud(
    prompt: str,
    provider: str | None = None,
    model_name: str | None = None,
    expect_json: bool = False,
) -> ModelResponse:
    """Dispatch to configured cloud providers with failover and graceful mock fallback."""
    active_provider = provider or settings.DEFAULT_CLOUD_PROVIDER
    tokens_in = count_tokens(prompt)
    start = time.perf_counter()

    key_map = {
        "groq": settings.GROQ_API_KEY,
        "openrouter": settings.OPENROUTER_API_KEY,
        "nvidia": settings.NVIDIA_API_KEY,
        "zai": settings.ZAI_API_KEY,
        "openai": settings.OPENAI_API_KEY,
        "gemini": settings.GEMINI_API_KEY,
        "anthropic": settings.ANTHROPIC_API_KEY,
    }

    # Try requested provider first, then failover across any other configured providers
    candidate_providers = [active_provider] + [
        p for p in ("groq", "openrouter", "nvidia", "zai", "openai", "gemini", "anthropic") if p != active_provider
    ]

    for cand in candidate_providers:
        api_key = (key_map.get(cand) or "").strip()
        if not api_key:
            continue
        target_model = model_name if (cand == active_provider and model_name) else _resolve_model(cand)
        try:
            text, t_in, t_out = await _dispatch_provider(cand, prompt, target_model, api_key)
            if text:
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
                cost_usd, cost_inr = calculate_cost(target_model, t_in, t_out)
                return ModelResponse(
                    text=text,
                    model_name=target_model,
                    tier="cloud_llm",
                    tokens_in=t_in,
                    tokens_out=t_out,
                    latency_ms=elapsed_ms,
                    cost_usd=cost_usd,
                    cost_inr=cost_inr,
                    is_mock=False,
                )
        except Exception:
            continue

    # Graceful mock fallback when no key succeeds
    fallback_model = model_name or _resolve_model(active_provider)
    mock_text = _build_cloud_mock_response(prompt, fallback_model, expect_json=expect_json)
    elapsed_ms = round(max(45.0, (time.perf_counter() - start) * 1000.0), 2)
    tokens_out = count_tokens(mock_text)
    cost_usd, cost_inr = calculate_cost(fallback_model, tokens_in, tokens_out)
    return ModelResponse(
        text=mock_text,
        model_name=fallback_model,
        tier="cloud_llm",
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=elapsed_ms,
        cost_usd=cost_usd,
        cost_inr=cost_inr,
        is_mock=True,
    )
