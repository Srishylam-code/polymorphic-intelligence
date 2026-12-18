"""Step 5: Live Ollama health probe, cloud API key verification, and psutil telemetry."""

from __future__ import annotations

from dataclasses import dataclass, field
import time
import httpx
import psutil

from backend.core.config import Settings, settings

_OLLAMA_PROBE_TTL_S = 10.0
_ollama_cache: tuple[float, bool, list[str], dict[str, int]] | None = None


@dataclass(frozen=True)
class SystemRegistrySnapshot:
    """Live hardware and model endpoint availability snapshot."""

    ollama_online: bool
    available_local_models: list[str] = field(default_factory=list)
    available_cloud_providers: list[str] = field(default_factory=list)
    masked_endpoints: list[str] = field(default_factory=list)
    preferred_local_model: str = "phi3:mini"
    largest_local_model: str = "llama3.2:3b"
    preferred_cloud_provider: str = "gemini"
    preferred_cloud_model: str = "gemini-2.5-flash"
    cpu_percent: float = 0.0
    ram_percent: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    ram_available_gb: float = 0.0
    local_load: float = 0.0  # Normalized [0.0, 1.0] composite system load


def _resolve_cloud_model(provider: str, cfg: Settings) -> str:
    mapping = {
        "groq": cfg.GROQ_MODEL,
        "openrouter": cfg.OPENROUTER_MODEL,
        "nvidia": cfg.NVIDIA_MODEL,
        "zai": cfg.ZAI_MODEL,
        "gemini": cfg.GEMINI_MODEL,
        "openai": cfg.OPENAI_MODEL,
        "anthropic": cfg.ANTHROPIC_MODEL,
    }
    return mapping.get(provider, cfg.GROQ_MODEL)


async def get_system_registry(cfg: Settings | None = None) -> SystemRegistrySnapshot:
    """Probe Ollama tags endpoint, inspect cloud credentials, and sample CPU/RAM via psutil."""
    active_cfg = cfg or settings

    ollama_online = False
    local_models: list[str] = []
    model_sizes: dict[str, int] = {}
    masked: list[str] = []

    global _ollama_cache
    now = time.monotonic()
    if _ollama_cache is not None and (now - _ollama_cache[0]) < _OLLAMA_PROBE_TTL_S:
        ollama_online, local_models, model_sizes = (
            _ollama_cache[1],
            list(_ollama_cache[2]),
            dict(_ollama_cache[3]),
        )
    else:
        try:
            async with httpx.AsyncClient(timeout=0.8) as client:
                resp = await client.get(f"{active_cfg.OLLAMA_BASE_URL.rstrip('/')}/api/tags")
                if resp.status_code == 200:
                    payload = resp.json()
                    for m in payload.get("models", []):
                        name = m.get("name", "")
                        if name:
                            local_models.append(name)
                            model_sizes[name] = int(m.get("size") or 0)
                    ollama_online = True
        except Exception:
            ollama_online = False
        _ollama_cache = (now, ollama_online, list(local_models), dict(model_sizes))

    if not ollama_online:
        masked.append(f"ollama:{active_cfg.OLLAMA_BASE_URL} (offline->mock)")

    vm = psutil.virtual_memory()
    cpu_pct = psutil.cpu_percent(interval=None)
    gb = 1024 ** 3
    avail_gb = round(vm.available / gb, 2)

    preferred_local = active_cfg.LOCAL_PRIMARY_MODEL
    if local_models:
        if active_cfg.LOCAL_PRIMARY_MODEL in local_models:
            preferred_local = active_cfg.LOCAL_PRIMARY_MODEL
        elif active_cfg.LOCAL_FALLBACK_MODEL in local_models:
            preferred_local = active_cfg.LOCAL_FALLBACK_MODEL
        else:
            preferred_local = local_models[0]

    # Pick largest local model that fits available memory (leave >= 1.5 GB headroom)
    largest_local = active_cfg.LOCAL_FALLBACK_MODEL or preferred_local
    if model_sizes:
        max_bytes = max(0.0, (avail_gb - 1.5) * gb)
        fitting = [(name, sz) for name, sz in model_sizes.items() if sz <= max_bytes or sz == 0]
        if fitting:
            largest_local = max(fitting, key=lambda item: item[1])[0]
        else:
            largest_local = preferred_local

    cloud_providers: list[str] = []
    key_map = {
        "groq": active_cfg.GROQ_API_KEY,
        "openrouter": active_cfg.OPENROUTER_API_KEY,
        "nvidia": active_cfg.NVIDIA_API_KEY,
        "zai": active_cfg.ZAI_API_KEY,
        "gemini": active_cfg.GEMINI_API_KEY,
        "openai": active_cfg.OPENAI_API_KEY,
        "anthropic": active_cfg.ANTHROPIC_API_KEY,
    }
    for provider, key in key_map.items():
        if key and key.strip():
            cloud_providers.append(provider)
        else:
            masked.append(f"cloud:{provider} (no_key->mock)")

    if active_cfg.DEFAULT_CLOUD_PROVIDER in cloud_providers:
        preferred_provider = active_cfg.DEFAULT_CLOUD_PROVIDER
    elif cloud_providers:
        preferred_provider = cloud_providers[0]
    else:
        preferred_provider = active_cfg.DEFAULT_CLOUD_PROVIDER

    preferred_cloud_model = _resolve_cloud_model(preferred_provider, active_cfg)

    # Normalized composite system load in [0.0, 1.0]
    local_load = round(
        max(0.0, min(1.0, 0.45 * (float(cpu_pct) / 100.0) + 0.55 * (float(vm.percent) / 100.0))),
        4,
    )

    return SystemRegistrySnapshot(
        ollama_online=ollama_online,
        available_local_models=local_models,
        available_cloud_providers=cloud_providers,
        masked_endpoints=masked,
        preferred_local_model=preferred_local,
        largest_local_model=largest_local,
        preferred_cloud_provider=preferred_provider,
        preferred_cloud_model=preferred_cloud_model,
        cpu_percent=round(float(cpu_pct), 1),
        ram_percent=round(float(vm.percent), 1),
        ram_used_gb=round(vm.used / gb, 2),
        ram_total_gb=round(vm.total / gb, 2),
        ram_available_gb=avail_gb,
        local_load=local_load,
    )
