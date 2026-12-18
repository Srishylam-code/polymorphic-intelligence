"""API endpoints: /api/query, /api/feedback, /api/suggestion-feedback, /api/telemetry, /api/models, /api/benchmark."""

from __future__ import annotations

from typing import Any, Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.complexity import estimate_complexity
from backend.core.config import estimate_counterfactual_cloud_cost, settings
from backend.core.preprocessor import PromptBufferExceededError, preprocess_prompt
from backend.core.privacy_guard import redact_pii, scan_privacy
from backend.core.recommender import classify_task, recommend_tool
from backend.core.registry import _resolve_cloud_model, get_system_registry
from backend.core.router import (
    ModelOverride,
    complexity_bucket,
    compute_effective_theta,
    route_request,
)
from backend.core.synthesizer import synthesize_response
from backend.db.database import get_active_db_backend, get_db
from backend.db.feedback_loop import (
    apply_feedback,
    apply_suggestion_feedback,
    get_active_theta,
    get_all_bandit_posteriors,
    get_bandit_posteriors,
    get_learned_tool_stats,
    update_bandit_arm,
)
from backend.db.models import ExecutionLog
from backend.eval.benchmark import run_evaluation_benchmark

router = APIRouter()


class QueryRequest(BaseModel):
    prompt: str = Field(..., min_length=1, description="Raw user prompt")
    session_id: str = Field(default="default", max_length=64)
    strict_privacy: bool = Field(default=False, description="Force local-only execution")
    allow_redacted_cloud_consent: bool = Field(
        default=False,
        description="Section 9 Case 3: allow masked PII prompt to escalate to Cloud with consent",
    )
    cost_pressure: float = Field(default=0.0, ge=0.0, le=1.0)
    model_override: ModelOverride = Field(default="auto")
    preferred_cloud_provider: Literal[
        "groq", "openrouter", "nvidia", "zai", "gemini", "openai", "anthropic"
    ] | None = None
    expect_json: bool = Field(default=False)


class FeedbackRequest(BaseModel):
    log_id: int
    rating: Literal[1, -1]
    override_model: str | None = None


class SuggestionFeedbackRequest(BaseModel):
    log_id: int
    rating: Literal[1, -1]


@router.post("/query")
async def execute_query(
    req: QueryRequest,
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Run the 10-step OS middleware pipeline + handoff recommender when handled == False."""
    # Step 2: Preprocess & buffer check
    try:
        preprocessed = preprocess_prompt(req.prompt)
    except PromptBufferExceededError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Step 3: Local privacy guard (Regex + Presidio/spaCy NER)
    privacy = scan_privacy(preprocessed.normalized_text, strict_privacy=req.strict_privacy)

    # Step 4: 5-feature complexity estimation (L, R, K, S, D)
    complexity = estimate_complexity(
        preprocessed.normalized_text,
        token_count=preprocessed.token_count,
    )

    # Task classification for handoff eligibility
    classification = classify_task(
        preprocessed.normalized_text,
        token_count=preprocessed.token_count,
        max_tokens=settings.MAX_PROMPT_TOKENS,
    )

    # Step 5: Live registry & system telemetry
    registry = await get_system_registry()
    if req.preferred_cloud_provider:
        cloud_model = _resolve_cloud_model(req.preferred_cloud_provider, settings)
        registry = registry.__class__(
            ollama_online=registry.ollama_online,
            available_local_models=registry.available_local_models,
            available_cloud_providers=registry.available_cloud_providers,
            masked_endpoints=registry.masked_endpoints,
            preferred_local_model=registry.preferred_local_model,
            largest_local_model=registry.largest_local_model,
            preferred_cloud_provider=req.preferred_cloud_provider,
            preferred_cloud_model=cloud_model,
            cpu_percent=registry.cpu_percent,
            ram_percent=registry.ram_percent,
            ram_used_gb=registry.ram_used_gb,
            ram_total_gb=registry.ram_total_gb,
            ram_available_gb=registry.ram_available_gb,
            local_load=registry.local_load,
        )

    theta_base = await get_active_theta(session)
    theta_effective = compute_effective_theta(
        theta_base=theta_base,
        cost_pressure=req.cost_pressure,
        local_load=registry.local_load,
    )
    bucket = complexity_bucket(complexity.score)

    # Handoff branch BEFORE inference (UNSUPPORTED media/automation, FILE_OUTPUT, OUT_OF_CONTEXT)
    if not classification.handled:
        learned_stats = await get_learned_tool_stats(
            session, classification.subject, classification.domain
        )
        sensitive_flag = privacy.is_sensitive or req.strict_privacy
        recommendation = recommend_tool(
            subject=classification.subject,
            domain=classification.domain,
            sensitive=sensitive_flag,
            learned_stats=learned_stats,
            prompt=preprocessed.normalized_text,
            task_key=classification.task_key,
        )
        handoff_tier = "local_slm" if sensitive_flag else "handoff"
        handoff_reason_text = (
            f"Stayed local: sensitive data detected; cannot hand off externally ({classification.handoff_reason})."
            if sensitive_flag
            else f"Handoff triggered ({classification.handoff_reason}) for {classification.subject} / {classification.domain}; recommended {recommendation['name']}."
        )
        answer_text = (
            f"Can't complete this task directly here ({classification.handoff_reason}). "
            + (
                "Sensitive data was detected, so this request stayed on your device."
                if sensitive_flag
                else f"Recommended tool: **{recommendation['name']}** ({recommendation['vendor']})."
            )
        )

        log_entry = ExecutionLog(
            session_id=req.session_id,
            prompt_sha256=preprocessed.prompt_sha256,
            token_count_in=preprocessed.token_count,
            token_count_out=0,
            feature_vector=complexity.as_vector_dict(),
            complexity_score=complexity.score,
            theta_route=theta_effective,
            is_sensitive=privacy.is_sensitive,
            strict_privacy=req.strict_privacy,
            privacy_entities=privacy.entities,
            selected_model=recommendation["name"],
            tier=handoff_tier,
            routing_reason=handoff_reason_text,
            fallback_triggered=False,
            validation_passed=True,
            low_confidence=False,
            consent_given=False,
            latency_ms=1.0,
            cost_usd=0.0,
            cost_inr=0.0,
            estimated_savings_usd=0.0,
            estimated_savings_inr=0.0,
            task_subject=classification.subject,
            task_domain=classification.domain,
            handled=False,
            handoff_reason=classification.handoff_reason,
            recommended_tool_id=recommendation["id"],
        )
        session.add(log_entry)
        await session.commit()
        await session.refresh(log_entry)

        return {
            "log_id": log_entry.id,
            "handled": False,
            "handoff_reason": classification.handoff_reason,
            "classification": {
                "subject": classification.subject,
                "domain": classification.domain,
            },
            "recommendation": recommendation,
            "response": {
                "text": answer_text,
                "model_name": recommendation["name"],
                "tier": handoff_tier,
                "is_mock": False,
            },
            "telemetry": {
                "complexity_score": complexity.score,
                "feature_vector": complexity.as_vector_dict(),
                "complexity_breakdown": {
                    "L": complexity.L,
                    "R": complexity.R,
                    "K": complexity.K,
                    "S": complexity.S,
                    "D": complexity.D,
                },
                "theta_route": theta_effective,
                "theta_base": theta_base,
                "cost_pressure": req.cost_pressure,
                "local_load": registry.local_load,
                "complexity_bucket": bucket,
                "is_borderline": False,
                "bandit_sampled": False,
                "redacted_for_cloud": False,
                "consent_given": False,
                "low_confidence": False,
                "is_sensitive": privacy.is_sensitive,
                "strict_privacy": req.strict_privacy,
                "privacy_entities": privacy.entities,
                "selected_model": recommendation["name"],
                "tier": handoff_tier,
                "routing_reason": handoff_reason_text,
                "fallback_triggered": False,
                "validation_passed": True,
                "latency_ms": 1.0,
                "tokens_in": preprocessed.token_count,
                "tokens_out": 0,
                "cost_inr": 0.0,
                "cost_usd": 0.0,
                "estimated_savings_inr": 0.0,
                "estimated_savings_usd": 0.0,
                "handled": False,
                "handoff_reason": classification.handoff_reason,
            },
        }

    # Standard OS Kernel Pipeline (handled == True initially)
    bandit_arms = await get_bandit_posteriors(session, bucket)

    # Step 6: OS Kernel arbitration
    routing = route_request(
        complexity_score=complexity.score,
        theta_route=theta_effective,
        privacy=privacy,
        registry=registry,
        model_override=req.model_override,
        allow_redacted_cloud_consent=req.allow_redacted_cloud_consent,
        bandit_posteriors=bandit_arms,
    )

    dispatch_prompt = preprocessed.normalized_text
    if routing.redacted_for_cloud and routing.selected_tier == "cloud_llm":
        dispatch_prompt = privacy.redacted_text or redact_pii(dispatch_prompt)[0]

    # Step 7: Synthesize, validate & apply Task 1 privacy-safe fallback
    synthesis = await synthesize_response(
        prompt=dispatch_prompt,
        routing=routing,
        privacy=privacy,
        expect_json=req.expect_json,
    )
    model_resp = synthesis.response

    # If synthesis still failed validation -> trigger VALIDATION_FAILED handoff recommendation
    handled = True
    handoff_reason: str | None = None
    recommendation: dict[str, Any] | None = None
    if not synthesis.validation_passed:
        handled = False
        handoff_reason = "VALIDATION_FAILED"
        learned_stats = await get_learned_tool_stats(
            session, classification.subject, classification.domain
        )
        recommendation = recommend_tool(
            subject=classification.subject,
            domain=classification.domain,
            sensitive=(privacy.is_sensitive or req.strict_privacy),
            learned_stats=learned_stats,
            prompt=preprocessed.normalized_text,
            task_key=classification.task_key,
        )

    await update_bandit_arm(
        session=session,
        bucket=bucket,
        route_tier=model_resp.tier,
        success=(synthesis.validation_passed and not synthesis.fallback_triggered),
        step=0.25,
    )

    # Step 8: Counterfactual savings accounting
    if model_resp.tier == "local_slm":
        savings_usd, savings_inr = estimate_counterfactual_cloud_cost(
            model_resp.tokens_in,
            model_resp.tokens_out,
        )
    else:
        savings_usd, savings_inr = 0.0, 0.0

    # Step 9: Persist anonymized ExecutionLog
    log_entry = ExecutionLog(
        session_id=req.session_id,
        prompt_sha256=preprocessed.prompt_sha256,
        token_count_in=model_resp.tokens_in,
        token_count_out=model_resp.tokens_out,
        feature_vector=complexity.as_vector_dict(),
        complexity_score=complexity.score,
        theta_route=theta_effective,
        is_sensitive=privacy.is_sensitive,
        strict_privacy=req.strict_privacy,
        privacy_entities=privacy.entities,
        selected_model=model_resp.model_name,
        tier=model_resp.tier,
        routing_reason=synthesis.final_routing_reason,
        fallback_triggered=synthesis.fallback_triggered,
        validation_passed=synthesis.validation_passed,
        low_confidence=synthesis.low_confidence,
        consent_given=synthesis.consent_given,
        latency_ms=model_resp.latency_ms,
        cost_usd=model_resp.cost_usd,
        cost_inr=model_resp.cost_inr,
        estimated_savings_usd=savings_usd,
        estimated_savings_inr=savings_inr,
        task_subject=classification.subject,
        task_domain=classification.domain,
        handled=handled,
        handoff_reason=handoff_reason,
        recommended_tool_id=recommendation["id"] if recommendation else None,
    )
    session.add(log_entry)
    await session.commit()
    await session.refresh(log_entry)

    return {
        "log_id": log_entry.id,
        "handled": handled,
        "handoff_reason": handoff_reason,
        "classification": {
            "subject": classification.subject,
            "domain": classification.domain,
        },
        "recommendation": recommendation,
        "response": {
            "text": model_resp.text,
            "model_name": model_resp.model_name,
            "tier": model_resp.tier,
            "is_mock": model_resp.is_mock,
        },
        "telemetry": {
            "complexity_score": complexity.score,
            "feature_vector": complexity.as_vector_dict(),
            "complexity_breakdown": {
                "L": complexity.L,
                "R": complexity.R,
                "K": complexity.K,
                "S": complexity.S,
                "D": complexity.D,
                "length_signal": complexity.length_signal,
                "syntax_signal": complexity.syntax_signal,
                "constraint_signal": complexity.constraint_signal,
                "reasoning_signal": complexity.reasoning_signal,
            },
            "theta_route": theta_effective,
            "theta_base": theta_base,
            "cost_pressure": req.cost_pressure,
            "local_load": registry.local_load,
            "complexity_bucket": bucket,
            "is_borderline": routing.is_borderline,
            "bandit_sampled": routing.bandit_sampled,
            "redacted_for_cloud": routing.redacted_for_cloud,
            "consent_given": synthesis.consent_given,
            "low_confidence": synthesis.low_confidence,
            "is_sensitive": privacy.is_sensitive,
            "strict_privacy": req.strict_privacy,
            "privacy_entities": privacy.entities,
            "selected_model": model_resp.model_name,
            "tier": model_resp.tier,
            "routing_reason": synthesis.final_routing_reason,
            "fallback_triggered": synthesis.fallback_triggered,
            "validation_passed": synthesis.validation_passed,
            "latency_ms": model_resp.latency_ms,
            "tokens_in": model_resp.tokens_in,
            "tokens_out": model_resp.tokens_out,
            "cost_inr": model_resp.cost_inr,
            "cost_usd": model_resp.cost_usd,
            "estimated_savings_inr": savings_inr,
            "estimated_savings_usd": savings_usd,
            "handled": handled,
            "handoff_reason": handoff_reason,
        },
    }


@router.post("/feedback")
async def submit_feedback(
    req: FeedbackRequest,
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Record user rating (+1 / -1), update Thompson Sampling posterior, and recalibrate theta_route."""
    try:
        result = await apply_feedback(
            session=session,
            log_id=req.log_id,
            rating=req.rating,
            override_model=req.override_model,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "log_id": result.log_id,
        "rating": result.rating,
        "theta_before": result.theta_before,
        "theta_after": result.theta_after,
        "threshold_updated": result.threshold_updated,
        "message": result.message,
    }


@router.post("/suggestion-feedback")
async def submit_suggestion_feedback(
    req: SuggestionFeedbackRequest,
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Record Good (+1) / Bad (-1) suggestion rating for a handoff tool recommendation."""
    try:
        return await apply_suggestion_feedback(
            session=session,
            log_id=req.log_id,
            rating=req.rating,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/telemetry")
async def get_telemetry(session: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Return cumulative KPI metrics, bandit posteriors, hardware stats, and recent logs."""
    result = await session.execute(select(ExecutionLog).order_by(desc(ExecutionLog.id)))
    all_logs = result.scalars().all()

    total_queries = len(all_logs)
    local_queries = sum(1 for row in all_logs if row.tier == "local_slm")
    cloud_queries = sum(1 for row in all_logs if row.tier == "cloud_llm")
    local_pct = round((local_queries / total_queries) * 100.0, 1) if total_queries else 0.0
    cloud_pct = round((cloud_queries / total_queries) * 100.0, 1) if total_queries else 0.0

    total_cost_usd = round(sum(row.cost_usd for row in all_logs), 6)
    total_cost_inr = round(sum(row.cost_inr for row in all_logs), 4)
    total_savings_usd = round(sum(row.estimated_savings_usd for row in all_logs), 6)
    total_savings_inr = round(sum(row.estimated_savings_inr for row in all_logs), 4)

    theta_base = await get_active_theta(session)
    registry = await get_system_registry()
    theta_effective = compute_effective_theta(theta_base, 0.0, registry.local_load)
    bandit_posteriors = await get_all_bandit_posteriors(session)

    recent_logs = [
        {
            "id": row.id,
            "created_at": row.created_at.isoformat(),
            "session_id": row.session_id,
            "prompt_sha256": row.prompt_sha256,
            "feature_vector": row.feature_vector,
            "complexity_score": row.complexity_score,
            "theta_route": row.theta_route,
            "is_sensitive": row.is_sensitive,
            "strict_privacy": row.strict_privacy,
            "privacy_entities": row.privacy_entities,
            "selected_model": row.selected_model,
            "tier": row.tier,
            "routing_reason": row.routing_reason,
            "fallback_triggered": row.fallback_triggered,
            "validation_passed": row.validation_passed,
            "low_confidence": row.low_confidence,
            "consent_given": row.consent_given,
            "handled": row.handled,
            "handoff_reason": row.handoff_reason,
            "task_subject": row.task_subject,
            "task_domain": row.task_domain,
            "recommended_tool_id": row.recommended_tool_id,
            "suggestion_rating": row.suggestion_rating,
            "latency_ms": row.latency_ms,
            "tokens_in": row.token_count_in,
            "tokens_out": row.token_count_out,
            "cost_inr": row.cost_inr,
            "cost_usd": row.cost_usd,
            "estimated_savings_inr": row.estimated_savings_inr,
            "estimated_savings_usd": row.estimated_savings_usd,
            "user_rating": row.user_rating,
        }
        for row in all_logs[:25]
    ]

    return {
        "total_queries": total_queries,
        "local_queries": local_queries,
        "cloud_queries": cloud_queries,
        "local_split_pct": local_pct,
        "cloud_split_pct": cloud_pct,
        "active_theta_route": theta_base,
        "effective_theta_route": theta_effective,
        "total_cost_usd": total_cost_usd,
        "total_cost_inr": total_cost_inr,
        "total_savings_usd": total_savings_usd,
        "total_savings_inr": total_savings_inr,
        "bandit_posteriors": bandit_posteriors,
        "system": {
            "cpu_percent": registry.cpu_percent,
            "ram_percent": registry.ram_percent,
            "ram_used_gb": registry.ram_used_gb,
            "ram_total_gb": registry.ram_total_gb,
            "ram_available_gb": registry.ram_available_gb,
            "local_load": registry.local_load,
            "ollama_online": registry.ollama_online,
            "db_backend": get_active_db_backend(),
        },
        "recent_logs": recent_logs,
    }


@router.get("/models")
async def get_models(session: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Return live model registry status, masked endpoints, and active threshold."""
    registry = await get_system_registry()
    theta_route = await get_active_theta(session)
    return {
        "active_theta_route": theta_route,
        "db_backend": get_active_db_backend(),
        "ollama_online": registry.ollama_online,
        "available_local_models": registry.available_local_models,
        "preferred_local_model": registry.preferred_local_model,
        "largest_local_model": registry.largest_local_model,
        "available_cloud_providers": registry.available_cloud_providers,
        "preferred_cloud_provider": registry.preferred_cloud_provider,
        "preferred_cloud_model": registry.preferred_cloud_model,
        "masked_endpoints": registry.masked_endpoints,
        "system": {
            "cpu_percent": registry.cpu_percent,
            "ram_percent": registry.ram_percent,
            "ram_used_gb": registry.ram_used_gb,
            "ram_total_gb": registry.ram_total_gb,
            "local_load": registry.local_load,
        },
    }


@router.get("/benchmark")
@router.post("/benchmark")
async def run_benchmark(session: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Run the Section 12 200-prompt evaluation across 5 baseline routing strategies."""
    theta_base = await get_active_theta(session)
    registry = await get_system_registry()
    theta_effective = compute_effective_theta(theta_base, 0.0, registry.local_load)
    return run_evaluation_benchmark(
        theta_route=theta_effective,
        local_load=registry.local_load,
    )
