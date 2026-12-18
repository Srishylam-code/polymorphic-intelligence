"""Step 7: Output validation (JSON, syntax, completeness) & privacy-safe fallback synthesis."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass

from backend.adapters import cloud_llms, local_ollama
from backend.core.config import ModelResponse
from backend.core.privacy_guard import PrivacyScanResult
from backend.core.router import RoutingDecision

_FENCED_BLOCK_RE = re.compile(r"```([a-zA-Z0-9_-]*)\n(.*?)```", re.DOTALL)


@dataclass(frozen=True)
class SynthesisResult:
    """Validated model output together with escalation/fallback telemetry."""

    response: ModelResponse
    fallback_triggered: bool
    validation_passed: bool
    validation_error: str | None
    final_routing_reason: str
    low_confidence: bool = False
    consent_given: bool = False


def validate_output(text: str, expect_json: bool = False) -> tuple[bool, str | None]:
    """Validate non-empty output, balanced fences, JSON, and Python AST."""
    if not text or not text.strip():
        return False, "Empty model response."

    stripped = text.strip()

    if stripped.count("```") % 2 != 0:
        return False, "Unbalanced Markdown code fences detected."

    blocks = _FENCED_BLOCK_RE.findall(stripped)

    if expect_json:
        json_candidates = [body.strip() for lang, body in blocks if lang.lower() == "json"]
        raw_candidate = json_candidates[0] if json_candidates else stripped
        try:
            json.loads(raw_candidate)
        except json.JSONDecodeError as exc:
            return False, f"Invalid JSON output: {exc.msg}"

    for lang, body in blocks:
        lang_l = lang.lower()
        if lang_l == "json" and not expect_json:
            try:
                json.loads(body.strip())
            except json.JSONDecodeError as exc:
                return False, f"Malformed fenced JSON block: {exc.msg}"
        elif lang_l in ("python", "py"):
            try:
                ast.parse(body)
            except SyntaxError as exc:
                return False, f"Invalid Python syntax in code block: {exc.msg}"

    return True, None


async def synthesize_response(
    prompt: str,
    routing: RoutingDecision,
    privacy: PrivacyScanResult,
    expect_json: bool = False,
) -> SynthesisResult:
    """Execute routed tier, validate output, and enforce Task 1 privacy-safe fallback rules."""
    consent_given = bool(routing.redacted_for_cloud)

    if routing.selected_tier == "local_slm":
        primary_resp = await local_ollama.generate_local(
            prompt=prompt,
            model_name=routing.selected_model,
            expect_json=expect_json,
        )
    else:
        primary_resp = await cloud_llms.generate_cloud(
            prompt=prompt,
            provider=routing.cloud_provider,
            model_name=routing.selected_model,
            expect_json=expect_json,
        )

    is_valid, err = validate_output(primary_resp.text, expect_json=expect_json)
    if is_valid:
        return SynthesisResult(
            response=primary_resp,
            fallback_triggered=False,
            validation_passed=True,
            validation_error=None,
            final_routing_reason=routing.routing_reason,
            low_confidence=False,
            consent_given=consent_given,
        )

    # Case 1: Non-sensitive prompt (or explicitly consented redacted prompt) -> auto-escalate to Cloud LLM
    if routing.selected_tier == "local_slm" and (not privacy.is_sensitive and not privacy.strict_privacy or routing.redacted_for_cloud):
        cloud_resp = await cloud_llms.generate_cloud(
            prompt=prompt,
            provider=routing.cloud_provider,
            expect_json=expect_json,
        )
        cloud_valid, cloud_err = validate_output(cloud_resp.text, expect_json=expect_json)
        combined_latency = round(primary_resp.latency_ms + cloud_resp.latency_ms, 2)
        merged_resp = cloud_resp.model_copy(update={"latency_ms": combined_latency})
        escalation_reason = (
            f"{routing.routing_reason} → Local SLM validation failed ({err}); "
            f"auto-escalated to Cloud LLM ({merged_resp.model_name})."
        )
        return SynthesisResult(
            response=merged_resp,
            fallback_triggered=True,
            validation_passed=cloud_valid,
            validation_error=cloud_err,
            final_routing_reason=escalation_reason,
            low_confidence=not cloud_valid,
            consent_given=consent_given,
        )

    # Case 2: Sensitive prompt (or strict privacy) -> NEVER call Cloud! Retry once on larger local model.
    if routing.selected_tier == "local_slm":
        alt_model = routing.fallback_local_model
        if alt_model and alt_model != routing.selected_model:
            retry_resp = await local_ollama.generate_local(
                prompt=prompt,
                model_name=alt_model,
                expect_json=expect_json,
            )
            retry_valid, retry_err = validate_output(retry_resp.text, expect_json=expect_json)
            combined_latency = round(primary_resp.latency_ms + retry_resp.latency_ms, 2)
            merged_local = retry_resp.model_copy(update={"latency_ms": combined_latency})
            if retry_valid:
                return SynthesisResult(
                    response=merged_local,
                    fallback_triggered=True,
                    validation_passed=True,
                    validation_error=None,
                    final_routing_reason=(
                        f"{routing.routing_reason} → Primary local validation failed ({err}); "
                        f"Stayed local: sensitive data retried on {alt_model}."
                    ),
                    low_confidence=False,
                    consent_given=False,
                )
            # Pick whichever local response has content
            best_local = merged_local if merged_local.text.strip() else primary_resp.model_copy(
                update={"latency_ms": combined_latency}
            )
            primary_resp = best_local
            err = retry_err

        # No larger model or retry still failed -> return best local answer with low_confidence=True
        safe_text = (
            primary_resp.text
            if primary_resp.text.strip()
            else "[Low Confidence] Local SLM returned an empty output; stayed local to protect sensitive data."
        )
        return SynthesisResult(
            response=primary_resp.model_copy(update={"text": safe_text}),
            fallback_triggered=True,
            validation_passed=False,
            validation_error=err,
            final_routing_reason=(
                f"{routing.routing_reason} → Stayed local: sensitive data (low confidence: {err})."
            ),
            low_confidence=True,
            consent_given=False,
        )

    return SynthesisResult(
        response=primary_resp,
        fallback_triggered=False,
        validation_passed=False,
        validation_error=err,
        final_routing_reason=f"{routing.routing_reason} (Validation warning: {err})",
        low_confidence=True,
        consent_given=consent_given,
    )
