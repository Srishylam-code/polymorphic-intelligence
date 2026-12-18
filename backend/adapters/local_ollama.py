"""Local SLM adapter (Ollama: phi3:mini / llama3.2:3b) with graceful mock fallback."""

from __future__ import annotations

import re
import time
import httpx

from backend.core.config import ModelResponse, settings
from backend.core.preprocessor import count_tokens


def _build_local_mock_response(prompt: str, model_name: str, expect_json: bool = False) -> str:
    """Generate a deterministic, context-aware local SLM fallback response when Ollama is offline."""
    lower = prompt.lower()

    if expect_json or "json" in lower:
        return (
            "```json\n"
            '{\n  "status": "ok",\n  "tier": "local_slm",\n  "model": "' + model_name + '",\n'
            '  "summary": "Processed locally without external API calls."\n}\n'
            "```"
        )

    # Date conversion preset support
    iso_match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", prompt)
    if iso_match and any(k in lower for k in ("date", "convert", "format", "dd/mm", "mm/dd")):
        year, month, day = iso_match.groups()
        return (
            f"Converted `{year}-{month}-{day}` locally via `{model_name}`:\n\n"
            f"- **DD/MM/YYYY:** `{day}/{month}/{year}`\n"
            f"- **MM/DD/YYYY:** `{month}/{day}/{year}`\n"
            f"- **RFC 2822 / Readable:** `{day}-{month}-{year}`\n\n"
            "_Executed on Local SLM tier (₹0.00 cost)._"
        )

    # Privacy-sensitive prompt handling
    if any(
        k in lower
        for k in ("@", "sk-", "aiza", "password", "aadhaar", "pan", "confidential", "api_key", "api key")
    ):
        return (
            f"### Local Zero-Exfiltration Processing (`{model_name}`)\n\n"
            "Your request contained sensitive credentials or PII and was **isolated to the local compute tier**. "
            "No data left this machine.\n\n"
            "**Recommended Local Actions:**\n"
            "1. Rotate any exposed API keys or passwords before committing to source control.\n"
            "2. Replace inline secrets with environment variables (e.g., `process.env` / `.env`).\n"
            "3. Use tokenized placeholders when sharing logs externally."
        )

    return (
        f"**Local SLM (`{model_name}`) Response:**\n\n"
        f"Processed locally at zero marginal cost (`₹0.00`).\n\n"
        f"- **Prompt summary:** {prompt[:160]}{'...' if len(prompt) > 160 else ''}\n"
        "- **Mode:** Graceful local fallback (start Ollama with `ollama serve` for live weights)."
    )


async def generate_local(
    prompt: str,
    model_name: str | None = None,
    expect_json: bool = False,
) -> ModelResponse:
    """Invoke local Ollama daemon, falling back gracefully to a deterministic mock if offline."""
    target_model = model_name or settings.LOCAL_PRIMARY_MODEL
    tokens_in = count_tokens(prompt)
    start = time.perf_counter()

    url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
    payload = {
        "model": target_model,
        "prompt": prompt,
        "stream": False,
        "keep_alive": "15m",
        "options": {
            "temperature": 0.2,
            "num_predict": 1024,
            "num_ctx": 4096,
        },
    }
    if expect_json:
        payload["format"] = "json"

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                text = (data.get("response") or "").strip()
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
                p_tokens = int(data.get("prompt_eval_count") or tokens_in)
                c_tokens = int(data.get("eval_count") or count_tokens(text))
                return ModelResponse(
                    text=text,
                    model_name=target_model,
                    tier="local_slm",
                    tokens_in=p_tokens,
                    tokens_out=c_tokens,
                    latency_ms=elapsed_ms,
                    cost_usd=0.0,
                    cost_inr=0.0,
                    is_mock=False,
                )
    except Exception:
        pass

    # Graceful offline fallback
    mock_text = _build_local_mock_response(prompt, target_model, expect_json=expect_json)
    elapsed_ms = round(max(12.5, (time.perf_counter() - start) * 1000.0), 2)
    tokens_out = count_tokens(mock_text)
    return ModelResponse(
        text=mock_text,
        model_name=target_model,
        tier="local_slm",
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=elapsed_ms,
        cost_usd=0.0,
        cost_inr=0.0,
        is_mock=True,
    )
