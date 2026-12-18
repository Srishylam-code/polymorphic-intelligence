"""Step 6: Dynamic OS Kernel arbitration, Thompson Sampling borderline zone, and privacy locks."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Literal

from backend.core.config import settings
from backend.core.privacy_guard import PrivacyScanResult
from backend.core.registry import SystemRegistrySnapshot

Tier = Literal["local_slm", "cloud_llm"]
ModelOverride = Literal["auto", "local_slm", "cloud_llm"]


@dataclass(frozen=True)
class BanditArmPosterior:
    """Beta(alpha, beta) posterior parameters for a route tier in a complexity bucket."""

    alpha: float = 1.0
    beta: float = 1.0


@dataclass(frozen=True)
class RoutingDecision:
    """Arbitration result emitted by the OS kernel router."""

    selected_tier: Tier
    selected_model: str
    fallback_local_model: str
    cloud_provider: str
    routing_reason: str
    privacy_override: bool
    manual_override: bool
    is_borderline: bool = False
    bandit_sampled: bool = False
    redacted_for_cloud: bool = False
    effective_theta: float = 0.55


def compute_effective_theta(
    theta_base: float,
    cost_pressure: float = 0.0,
    local_load: float = 0.0,
) -> float:
    """Section 8 dynamic threshold: clip(theta_base + a*cost_pressure - b*local_load, theta_min, theta_max)."""
    raw = (
        theta_base
        + settings.COST_PRESSURE_WEIGHT_A * max(0.0, min(1.0, cost_pressure))
        - settings.LOCAL_LOAD_WEIGHT_B * max(0.0, min(1.0, local_load))
    )
    clamped = max(settings.THETA_MIN, min(settings.THETA_MAX, raw))
    return round(clamped, 4)


def complexity_bucket(score: float) -> str:
    """Map C in [0, 1] to discrete Thompson Sampling complexity buckets."""
    if score < 0.35:
        return "low"
    if score <= 0.70:
        return "borderline"
    return "high"


def route_request(
    complexity_score: float,
    theta_route: float,
    privacy: PrivacyScanResult,
    registry: SystemRegistrySnapshot,
    model_override: ModelOverride = "auto",
    allow_redacted_cloud_consent: bool = False,
    bandit_posteriors: dict[str, BanditArmPosterior] | None = None,
) -> RoutingDecision:
    """Arbitrate target compute tier using privacy guardrails, overrides, C vs theta_route, and bandit sampling."""
    local_model = registry.preferred_local_model
    largest_local = registry.largest_local_model or local_model
    cloud_model = registry.preferred_cloud_model
    cloud_provider = registry.preferred_cloud_provider
    is_borderline = abs(complexity_score - theta_route) < settings.BORDERLINE_DELTA

    # Rule 1: Privacy Guard invariant — sensitive PII or strict privacy ALWAYS forces Local SLM
    # unless user explicitly opted into PII redaction AND strict_privacy is off.
    can_use_redacted_cloud = (
        privacy.is_sensitive
        and allow_redacted_cloud_consent
        and not privacy.strict_privacy
    )

    if privacy.cloud_blocked and not can_use_redacted_cloud:
        if privacy.is_sensitive:
            entities_str = ", ".join(privacy.entities)
            chosen_local = largest_local if registry.available_local_models else local_model
            reason = (
                f"Stayed local: sensitive data [{entities_str}] blocked from external cloud APIs. "
                f"Routed to Local SLM ({chosen_local}) at ₹0 cost."
            )
            if model_override == "cloud_llm":
                reason += " (Overrode manual Cloud LLM request for zero-exfiltration safety.)"
        else:
            chosen_local = local_model
            reason = (
                f"Stayed local: strict privacy mode enabled; external cloud APIs blocked. "
                f"Pinned to Local SLM ({chosen_local}) at ₹0 cost."
            )
        return RoutingDecision(
            selected_tier="local_slm",
            selected_model=chosen_local,
            fallback_local_model=largest_local,
            cloud_provider=cloud_provider,
            routing_reason=reason,
            privacy_override=True,
            manual_override=False,
            is_borderline=is_borderline,
            redacted_for_cloud=False,
            effective_theta=theta_route,
        )

    # Rule 2: Manual override (safe because privacy passed or consented redaction active)
    if model_override == "local_slm":
        return RoutingDecision(
            selected_tier="local_slm",
            selected_model=local_model,
            fallback_local_model=largest_local,
            cloud_provider=cloud_provider,
            routing_reason=(
                f"Manual override selected Local SLM ({local_model}) at ₹0 cost "
                f"(C={complexity_score:.2f}, θ_route={theta_route:.2f})."
            ),
            privacy_override=False,
            manual_override=True,
            is_borderline=is_borderline,
            redacted_for_cloud=False,
            effective_theta=theta_route,
        )

    if model_override == "cloud_llm":
        redaction_note = (
            " User consent given: PII redacted before cloud dispatch."
            if can_use_redacted_cloud
            else ""
        )
        return RoutingDecision(
            selected_tier="cloud_llm",
            selected_model=cloud_model,
            fallback_local_model=largest_local,
            cloud_provider=cloud_provider,
            routing_reason=(
                f"Manual override escalated execution to Cloud LLM ({cloud_model}) "
                f"(C={complexity_score:.2f}, θ_route={theta_route:.2f}).{redaction_note}"
            ),
            privacy_override=False,
            manual_override=True,
            is_borderline=is_borderline,
            redacted_for_cloud=can_use_redacted_cloud,
            effective_theta=theta_route,
        )

    # Rule 3: Borderline Thompson Sampling when posterior data has been collected
    if is_borderline and bandit_posteriors and not can_use_redacted_cloud:
        local_arm = bandit_posteriors.get("local_slm", BanditArmPosterior())
        cloud_arm = bandit_posteriors.get("cloud_llm", BanditArmPosterior())
        if (local_arm.alpha + local_arm.beta) > 2.5 or (cloud_arm.alpha + cloud_arm.beta) > 2.5:
            sample_local = random.betavariate(local_arm.alpha, local_arm.beta)
            sample_cloud = random.betavariate(cloud_arm.alpha, cloud_arm.beta)
            if sample_local >= sample_cloud:
                return RoutingDecision(
                    selected_tier="local_slm",
                    selected_model=local_model,
                    fallback_local_model=largest_local,
                    cloud_provider=cloud_provider,
                    routing_reason=(
                        f"Borderline zone (|C−θ|={abs(complexity_score - theta_route):.2f} < {settings.BORDERLINE_DELTA:.2f}): "
                        f"Thompson Sampling favored Local SLM ({local_model}) "
                        f"[θ_sample={sample_local:.2f} ≥ {sample_cloud:.2f}]."
                    ),
                    privacy_override=False,
                    manual_override=False,
                    is_borderline=True,
                    bandit_sampled=True,
                    effective_theta=theta_route,
                )
            return RoutingDecision(
                selected_tier="cloud_llm",
                selected_model=cloud_model,
                fallback_local_model=largest_local,
                cloud_provider=cloud_provider,
                routing_reason=(
                    f"Borderline zone (|C−θ|={abs(complexity_score - theta_route):.2f} < {settings.BORDERLINE_DELTA:.2f}): "
                    f"Thompson Sampling favored Cloud LLM ({cloud_model}) "
                    f"[θ_sample={sample_cloud:.2f} > {sample_local:.2f}]."
                ),
                privacy_override=False,
                manual_override=False,
                is_borderline=True,
                bandit_sampled=True,
                effective_theta=theta_route,
            )

    # Rule 4: Standard Complexity vs. Dynamic Threshold Arbitration
    if complexity_score <= theta_route:
        return RoutingDecision(
            selected_tier="local_slm",
            selected_model=local_model,
            fallback_local_model=largest_local,
            cloud_provider=cloud_provider,
            routing_reason=(
                f"Complexity C={complexity_score:.2f} ≤ θ_route={theta_route:.2f} and "
                f"privacy scan clean; dispatched to Local SLM ({local_model}) at ₹0 cost."
            ),
            privacy_override=False,
            manual_override=False,
            is_borderline=is_borderline,
            redacted_for_cloud=False,
            effective_theta=theta_route,
        )

    redaction_note = (
        f" User consent given: PII [{', '.join(privacy.entities)}] redacted before cloud dispatch."
        if can_use_redacted_cloud
        else ""
    )
    return RoutingDecision(
        selected_tier="cloud_llm",
        selected_model=cloud_model,
        fallback_local_model=largest_local,
        cloud_provider=cloud_provider,
        routing_reason=(
            f"Complexity C={complexity_score:.2f} > θ_route={theta_route:.2f}; "
            f"escalated to Cloud LLM ({cloud_model}) for deep reasoning.{redaction_note}"
        ),
        privacy_override=False,
        manual_override=False,
        is_borderline=is_borderline,
        redacted_for_cloud=can_use_redacted_cloud,
        effective_theta=theta_route,
    )
