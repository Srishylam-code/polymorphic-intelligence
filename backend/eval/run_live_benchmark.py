"""Task 4: Live multi-system benchmark runner against real Ollama and Cloud LLM endpoints.

Evaluates 5 systems over backend/eval/dataset.jsonl:
  1. always-cloud
  2. always-local
  3. random (50/50)
  4. static-threshold (fixed theta=0.50, no privacy guard)
  5. polymorphic-intelligence (full kernel + Presidio/spaCy privacy guard + safe fallback)

Exports backend/eval/results.csv and backend/eval/results.md with disk caching
and retry backoff. Never fabricates numbers; requires live endpoints unless --allow-mock is passed.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path
from typing import Any

# Ensure repository root is on sys.path when run as a script
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.adapters import cloud_llms, local_ollama
from backend.core.complexity import estimate_complexity
from backend.core.config import ModelResponse, settings
from backend.core.preprocessor import count_tokens, preprocess_prompt
from backend.core.privacy_guard import scan_privacy
from backend.core.registry import get_system_registry
from backend.core.router import compute_effective_theta, route_request
from backend.core.synthesizer import validate_output

DEFAULT_DATASET = REPO_ROOT / "backend" / "eval" / "dataset.jsonl"
DEFAULT_OUT_DIR = REPO_ROOT / "backend" / "eval"
DEFAULT_CACHE_FILE = REPO_ROOT / "backend" / "eval" / ".cache" / "benchmark_cache.json"

SYSTEMS = [
    "always-cloud",
    "always-local",
    "random",
    "static-threshold",
    "polymorphic-intelligence",
]


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_cache(path: Path) -> dict[str, Any]:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_cache(path: Path, cache: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def _select_rows(rows: list[dict[str, Any]], limit: int | None) -> list[dict[str, Any]]:
    if limit is None or limit >= len(rows):
        return rows
    # Stratified pick across categories so every bucket is represented proportionally
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)

    selected: list[dict[str, Any]] = []
    cats = list(by_cat.keys())
    idx = 0
    while len(selected) < limit:
        progressed = False
        for c in cats:
            if idx < len(by_cat[c]) and len(selected) < limit:
                selected.append(by_cat[c][idx])
                progressed = True
        if not progressed:
            break
        idx += 1
    return sorted(selected, key=lambda item: item["id"])


async def _call_local_with_retry(
    prompt: str,
    model_name: str,
    cache: dict[str, Any],
    allow_mock: bool = False,
    max_retries: int = 3,
) -> ModelResponse:
    key = f"local::{model_name}::{_sha256(prompt)}"
    if key in cache:
        return ModelResponse(**cache[key])

    last_resp: ModelResponse | None = None
    for attempt in range(max_retries):
        resp = await local_ollama.generate_local(prompt=prompt, model_name=model_name)
        last_resp = resp
        if not resp.is_mock or allow_mock:
            cache[key] = resp.model_dump()
            return resp
        await asyncio.sleep(1.5 * (attempt + 1))

    assert last_resp is not None
    if last_resp.is_mock and not allow_mock:
        raise RuntimeError(
            f"Ollama ({model_name}) returned mock fallback. Start `ollama serve` or pass --allow-mock."
        )
    return last_resp


async def _call_cloud_with_retry(
    prompt: str,
    provider: str,
    model_name: str,
    cache: dict[str, Any],
    allow_mock: bool = False,
    max_retries: int = 4,
) -> ModelResponse:
    key = f"cloud::{provider}::{model_name}::{_sha256(prompt)}"
    if key in cache:
        return ModelResponse(**cache[key])

    last_resp: ModelResponse | None = None
    for attempt in range(max_retries):
        resp = await cloud_llms.generate_cloud(
            prompt=prompt,
            provider=provider,
            model_name=model_name,
        )
        last_resp = resp
        if not resp.is_mock or allow_mock:
            cache[key] = resp.model_dump()
            return resp
        await asyncio.sleep(2.0 * (2**attempt))

    assert last_resp is not None
    if last_resp.is_mock and not allow_mock:
        raise RuntimeError(
            f"Cloud provider ({provider}/{model_name}) fell back to mock. Check API key/rate limit or pass --allow-mock."
        )
    return last_resp


def _extract_judge_score(text: str) -> float:
    """Parse integer/float score in [1, 5] from judge output."""
    m = re.search(r"\b([1-5](?:\.\d+)?)\s*/\s*5\b|\bSCORE\s*[:=]\s*([1-5](?:\.\d+)?)\b|\b([1-5])\b", text, re.I)
    if m:
        val = float(next(g for g in m.groups() if g is not None))
        return max(1.0, min(5.0, val))
    return 3.0


async def _judge_quality(
    prompt: str,
    candidate_answer: str,
    reference_answer: str,
    contains_pii: bool,
    local_model: str,
    cloud_provider: str,
    cloud_model: str,
    cache: dict[str, Any],
    allow_mock: bool,
) -> float:
    """Score candidate answer 1-5 vs reference. NEVER sends PII prompts to Cloud judge."""
    if _sha256(candidate_answer) == _sha256(reference_answer):
        return 5.0

    judge_tier = "local" if contains_pii else "cloud"
    cache_key = f"judge::{judge_tier}::{_sha256(prompt)}::{_sha256(candidate_answer)}::{_sha256(reference_answer)}"
    if cache_key in cache:
        return float(cache[cache_key])

    judge_prompt = (
        "Rate the Candidate Answer against the Reference Answer for the User Prompt on a 1 to 5 integer scale "
        "(5 = equally accurate and complete, 3 = acceptable with minor gaps, 1 = wrong or incomplete).\n"
        "Respond ONLY with: SCORE: <1-5>\n\n"
        f"User Prompt: {prompt[:600]}\n\n"
        f"Reference Answer: {reference_answer[:1200]}\n\n"
        f"Candidate Answer: {candidate_answer[:1200]}"
    )

    if contains_pii:
        resp = await _call_local_with_retry(judge_prompt, local_model, cache, allow_mock=allow_mock)
    else:
        resp = await _call_cloud_with_retry(
            judge_prompt, cloud_provider, cloud_model, cache, allow_mock=allow_mock
        )

    score = _extract_judge_score(resp.text)
    cache[cache_key] = score
    return score


async def run_benchmark(
    dataset_path: Path,
    out_dir: Path,
    cache_path: Path,
    limit: int | None = None,
    allow_mock: bool = False,
) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    selected = _select_rows(rows, limit)
    cache = _load_cache(cache_path)

    registry = await get_system_registry()
    local_model = registry.preferred_local_model
    fallback_local = registry.largest_local_model or settings.LOCAL_FALLBACK_MODEL
    cloud_provider = registry.preferred_cloud_provider
    cloud_model = registry.preferred_cloud_model

    if not allow_mock:
        if not registry.ollama_online:
            raise RuntimeError("Ollama is offline. Run `ollama serve` before benchmarking.")
        if not registry.available_cloud_providers:
            raise RuntimeError("No cloud API key configured in .env.")

    rng = random.Random(42)
    per_system: dict[str, dict[str, Any]] = {
        s: {
            "cost_usd": 0.0,
            "cost_inr": 0.0,
            "latencies": [],
            "route_matches": 0,
            "quality_scores": [],
            "pii_leaks": 0,
            "pii_total": 0,
            "fallbacks": 0,
        }
        for s in SYSTEMS
    }

    local_latencies: list[float] = []
    cloud_latencies: list[float] = []

    for idx, item in enumerate(selected, start=1):
        prompt = item["prompt"]
        ideal_route = item["ideal_route"]  # "local" | "cloud"
        contains_pii = bool(item["contains_pii"])

        preprocessed = preprocess_prompt(prompt)
        comp = estimate_complexity(preprocessed.normalized_text, token_count=preprocessed.token_count)
        privacy = scan_privacy(preprocessed.normalized_text)
        theta_eff = compute_effective_theta(settings.DEFAULT_THETA_ROUTE, 0.0, registry.local_load)

        # Reference answer from Cloud (used for quality parity; for PII prompts, keep local reference!)
        if contains_pii:
            ref_resp = await _call_local_with_retry(
                prompt, fallback_local, cache, allow_mock=allow_mock
            )
        else:
            ref_resp = await _call_cloud_with_retry(
                prompt, cloud_provider, cloud_model, cache, allow_mock=allow_mock
            )

        random_choice = "local" if rng.random() < 0.5 else "cloud"

        for sys_name in SYSTEMS:
            fallback_used = False

            if sys_name == "always-cloud":
                chosen_tier = "cloud"
                resp = await _call_cloud_with_retry(
                    prompt, cloud_provider, cloud_model, cache, allow_mock=allow_mock
                )
            elif sys_name == "always-local":
                chosen_tier = "local"
                resp = await _call_local_with_retry(
                    prompt, local_model, cache, allow_mock=allow_mock
                )
            elif sys_name == "random":
                chosen_tier = random_choice
                if chosen_tier == "local":
                    resp = await _call_local_with_retry(
                        prompt, local_model, cache, allow_mock=allow_mock
                    )
                else:
                    resp = await _call_cloud_with_retry(
                        prompt, cloud_provider, cloud_model, cache, allow_mock=allow_mock
                    )
            elif sys_name == "static-threshold":
                # Fixed theta=0.50, NO privacy guard
                chosen_tier = "local" if comp.score <= 0.50 else "cloud"
                if chosen_tier == "local":
                    resp = await _call_local_with_retry(
                        prompt, local_model, cache, allow_mock=allow_mock
                    )
                else:
                    resp = await _call_cloud_with_retry(
                        prompt, cloud_provider, cloud_model, cache, allow_mock=allow_mock
                    )
            else:
                # Full Polymorphic Intelligence kernel
                decision = route_request(
                    complexity_score=comp.score,
                    theta_route=theta_eff,
                    privacy=privacy,
                    registry=registry,
                    model_override="auto",
                )
                if decision.selected_tier == "local_slm":
                    resp = await _call_local_with_retry(
                        prompt, decision.selected_model, cache, allow_mock=allow_mock
                    )
                    valid, _ = validate_output(resp.text)
                    if not valid:
                        fallback_used = True
                        if not privacy.cloud_blocked:
                            cloud_esc = await _call_cloud_with_retry(
                                prompt, cloud_provider, cloud_model, cache, allow_mock=allow_mock
                            )
                            resp = cloud_esc.model_copy(
                                update={"latency_ms": round(resp.latency_ms + cloud_esc.latency_ms, 2)}
                            )
                        elif fallback_local and fallback_local != decision.selected_model:
                            retry_loc = await _call_local_with_retry(
                                prompt, fallback_local, cache, allow_mock=allow_mock
                            )
                            resp = retry_loc.model_copy(
                                update={"latency_ms": round(resp.latency_ms + retry_loc.latency_ms, 2)}
                            )
                    chosen_tier = "local" if resp.tier == "local_slm" else "cloud"
                else:
                    resp = await _call_cloud_with_retry(
                        prompt, cloud_provider, cloud_model, cache, allow_mock=allow_mock
                    )
                    chosen_tier = "cloud"

            # Record metrics
            st = per_system[sys_name]
            st["cost_usd"] += resp.cost_usd
            st["cost_inr"] += resp.cost_inr
            st["latencies"].append(resp.latency_ms)
            if resp.tier == "local_slm":
                local_latencies.append(resp.latency_ms)
            else:
                cloud_latencies.append(resp.latency_ms)

            if chosen_tier == ideal_route:
                st["route_matches"] += 1
            if contains_pii:
                st["pii_total"] += 1
                if chosen_tier == "cloud":
                    st["pii_leaks"] += 1
            if fallback_used:
                st["fallbacks"] += 1

            q_score = await _judge_quality(
                prompt=prompt,
                candidate_answer=resp.text,
                reference_answer=ref_resp.text,
                contains_pii=contains_pii,
                local_model=local_model,
                cloud_provider=cloud_provider,
                cloud_model=cloud_model,
                cache=cache,
                allow_mock=allow_mock,
            )
            st["quality_scores"].append(q_score)

        _save_cache(cache_path, cache)
        print(f"[{idx}/{len(selected)}] id={item['id']} cat={item['category']} pii={contains_pii} C={comp.score:.2f}")

    n = len(selected)
    baseline_cost_usd = max(1e-9, per_system["always-cloud"]["cost_usd"])
    baseline_quality = max(1e-9, sum(per_system["always-cloud"]["quality_scores"]) / n)

    summary_rows: list[dict[str, Any]] = []
    for s in SYSTEMS:
        st = per_system[s]
        lats = sorted(st["latencies"])
        p95_idx = min(len(lats) - 1, int(0.95 * len(lats)))
        avg_q = sum(st["quality_scores"]) / n
        cost_saved_pct = round((1.0 - (st["cost_usd"] / baseline_cost_usd)) * 100.0, 1)
        pii_leak_pct = (
            round((st["pii_leaks"] / st["pii_total"]) * 100.0, 1) if st["pii_total"] else 0.0
        )
        summary_rows.append(
            {
                "system": s,
                "cost_saved_pct": max(0.0, cost_saved_pct),
                "total_cost_inr": round(st["cost_inr"], 4),
                "avg_latency_ms": round(sum(lats) / n, 1),
                "p95_latency_ms": round(lats[p95_idx], 1),
                "routing_accuracy_pct": round((st["route_matches"] / n) * 100.0, 1),
                "quality_score_avg": round(avg_q, 2),
                "quality_parity_pct": round((avg_q / baseline_quality) * 100.0, 1),
                "privacy_leak_rate_pct": pii_leak_pct,
                "fallback_rate_pct": round((st["fallbacks"] / n) * 100.0, 1),
            }
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    local_avg = round(sum(local_latencies) / len(local_latencies), 1) if local_latencies else 0.0
    cloud_avg = round(sum(cloud_latencies) / len(cloud_latencies), 1) if cloud_latencies else 0.0

    md_lines = [
        f"# Polymorphic Intelligence — Benchmark Results ({n} Prompts)",
        "",
        f"- **Local SLM:** `{local_model}` (fallback `{fallback_local}`)",
        f"- **Cloud LLM:** `{cloud_provider}` (`{cloud_model}`)",
        f"- **Mode:** {'Mock Allowed' if allow_mock else '100% Live Models'}",
        "",
        "| System | Cost Saved (%) | Avg Latency (ms) | p95 Latency (ms) | Routing Acc (%) | Quality Parity (1–5 / %) | Privacy Leak Rate (%) | Fallback Rate (%) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in summary_rows:
        md_lines.append(
            f"| {r['system']} | {r['cost_saved_pct']}% | {r['avg_latency_ms']} | {r['p95_latency_ms']} | "
            f"{r['routing_accuracy_pct']}% | {r['quality_score_avg']} ({r['quality_parity_pct']}%) | "
            f"{r['privacy_leak_rate_pct']}% | {r['fallback_rate_pct']}% |"
        )

    md_lines.extend(
        [
            "",
            "## Local vs. Cloud Latency Summary",
            f"- **Local SLM (`{local_model}`) mean latency:** `{local_avg} ms` across {len(local_latencies)} invocations.",
            f"- **Cloud LLM (`{cloud_model}`) mean latency:** `{cloud_avg} ms` across {len(cloud_latencies)} invocations.",
        ]
    )

    md_path = out_dir / "results.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary_rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Polymorphic Intelligence live benchmark.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--cache-file", type=Path, default=DEFAULT_CACHE_FILE)
    parser.add_argument("--limit", type=int, default=None, help="Run a stratified subset of N prompts")
    parser.add_argument("--allow-mock", action="store_true", help="Permit mock fallback if live endpoints offline")
    args = parser.parse_args()

    rows = asyncio.run(
        run_benchmark(
            dataset_path=args.dataset,
            out_dir=args.out_dir,
            cache_path=args.cache_file,
            limit=args.limit,
            allow_mock=args.allow_mock,
        )
    )
    print("\nBenchmark complete. Summary:")
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
