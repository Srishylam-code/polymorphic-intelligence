"""Step 10: Closed-loop dynamic theta_route recalibration & Thompson Sampling bandit."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.core.router import BanditArmPosterior, complexity_bucket
from backend.db.models import BanditPosterior, ExecutionLog, SystemState


@dataclass(frozen=True)
class FeedbackResult:
    """Outcome of processing user feedback, updating theta_route and Bandit posteriors."""

    log_id: int
    rating: int
    theta_before: float
    theta_after: float
    threshold_updated: bool
    message: str


async def get_or_create_system_state(session: AsyncSession) -> SystemState:
    """Fetch singleton SystemState (id=1), initializing with default theta_route if absent."""
    state = await session.get(SystemState, 1)
    if state is None:
        state = SystemState(id=1, theta_route=settings.DEFAULT_THETA_ROUTE, total_feedback_count=0)
        session.add(state)
        await session.commit()
        await session.refresh(state)
    return state


async def get_active_theta(session: AsyncSession) -> float:
    """Return the active persisted theta_route routing threshold."""
    state = await get_or_create_system_state(session)
    return round(float(state.theta_route), 4)


async def get_bandit_posteriors(
    session: AsyncSession, bucket: str
) -> dict[str, BanditArmPosterior]:
    """Fetch Beta(alpha, beta) posteriors for local_slm and cloud_llm in a complexity bucket."""
    rows = (
        await session.execute(
            select(BanditPosterior).where(BanditPosterior.bucket == bucket)
        )
    ).scalars().all()
    posteriors = {
        "local_slm": BanditArmPosterior(alpha=1.0, beta=1.0),
        "cloud_llm": BanditArmPosterior(alpha=1.0, beta=1.0),
    }
    for row in rows:
        posteriors[row.route_tier] = BanditArmPosterior(alpha=row.alpha, beta=row.beta)
    return posteriors


async def get_all_bandit_posteriors(session: AsyncSession) -> list[dict[str, object]]:
    """Return all complexity-bucket bandit arms for telemetry display."""
    rows = (await session.execute(select(BanditPosterior))).scalars().all()
    return [
        {
            "bucket": row.bucket,
            "route_tier": row.route_tier,
            "alpha": round(float(row.alpha), 2),
            "beta": round(float(row.beta), 2),
            "mean_success": round(float(row.alpha) / float(row.alpha + row.beta), 3),
        }
        for row in rows
    ]


async def update_bandit_arm(
    session: AsyncSession,
    bucket: str,
    route_tier: str,
    success: bool,
    step: float = 1.0,
) -> None:
    """Update Beta(alpha, beta) posterior for a complexity bucket and route tier."""
    arm = (
        await session.execute(
            select(BanditPosterior).where(
                BanditPosterior.bucket == bucket,
                BanditPosterior.route_tier == route_tier,
            )
        )
    ).scalar_one_or_none()

    if arm is None:
        arm = BanditPosterior(bucket=bucket, route_tier=route_tier, alpha=1.0, beta=1.0)
        session.add(arm)

    if success:
        arm.alpha = round(float(arm.alpha) + step, 4)
    else:
        arm.beta = round(float(arm.beta) + step, 4)
    arm.updated_at = datetime.now(timezone.utc)


def _clamp_theta(value: float) -> float:
    return round(max(settings.THETA_MIN, min(settings.THETA_MAX, value)), 4)


async def apply_feedback(
    session: AsyncSession,
    log_id: int,
    rating: int,
    override_model: str | None = None,
) -> FeedbackResult:
    """Record user feedback (+1/-1), update Beta(alpha, beta) bandit, and recalibrate theta_route."""
    if rating not in (1, -1):
        raise ValueError("Rating must be +1 or -1.")

    log_entry = await session.get(ExecutionLog, log_id)
    if log_entry is None:
        raise LookupError(f"ExecutionLog with id={log_id} not found.")

    log_entry.user_rating = rating
    if override_model:
        log_entry.override_model = override_model

    # Update Thompson Sampling Beta posterior for this complexity bucket + tier
    bucket = complexity_bucket(log_entry.complexity_score)
    await update_bandit_arm(
        session=session,
        bucket=bucket,
        route_tier=log_entry.tier,
        success=(rating == 1 and not override_model),
        step=1.0,
    )

    state = await get_or_create_system_state(session)
    theta_before = round(float(state.theta_route), 4)
    theta_after = theta_before
    message = "Feedback recorded; routing threshold θ_route unchanged."

    if log_entry.tier == "local_slm":
        if rating == -1 and log_entry.complexity_score >= (theta_before - 0.15):
            theta_after = _clamp_theta(theta_before - 0.02)
            message = (
                f"Local SLM received negative feedback on borderline query "
                f"(C={log_entry.complexity_score:.2f} ≥ {theta_before - 0.15:.2f}); "
                f"decreased θ_route from {theta_before:.2f} to {theta_after:.2f} "
                f"and updated Bandit[{bucket}]."
            )
        elif rating == -1:
            message = (
                f"Feedback recorded in Bandit[{bucket}]; query complexity C={log_entry.complexity_score:.2f} "
                f"was not borderline (< {theta_before - 0.15:.2f}), so θ_route remained {theta_before:.2f}."
            )
        elif rating == 1:
            theta_after = _clamp_theta(theta_before + 0.01)
            message = (
                f"Local SLM received positive feedback; "
                f"increased θ_route from {theta_before:.2f} to {theta_after:.2f} "
                f"and updated Bandit[{bucket}]."
            )
    else:
        message = f"Cloud LLM feedback recorded in Bandit[{bucket}]; θ_route calibration unchanged."

    threshold_updated = theta_after != theta_before
    state.theta_route = theta_after
    state.total_feedback_count = int(state.total_feedback_count) + 1
    state.updated_at = datetime.now(timezone.utc)

    await session.commit()

    return FeedbackResult(
        log_id=log_id,
        rating=rating,
        theta_before=theta_before,
        theta_after=theta_after,
        threshold_updated=threshold_updated,
        message=message,
    )


async def get_learned_tool_stats(
    session: AsyncSession,
    subject: str,
    domain: str,
) -> dict[str, tuple[int, int]]:
    """Aggregate (good_count, bad_count) per recommended tool for a (subject, domain) pair."""
    rows = (
        await session.execute(
            select(ExecutionLog.recommended_tool_id, ExecutionLog.suggestion_rating).where(
                ExecutionLog.task_subject == subject,
                ExecutionLog.task_domain == domain,
                ExecutionLog.recommended_tool_id.is_not(None),
                ExecutionLog.suggestion_rating.is_not(None),
            )
        )
    ).all()

    counts: dict[str, list[int]] = {}
    for tool_id, rating in rows:
        if not tool_id:
            continue
        pair = counts.setdefault(tool_id, [0, 0])
        if rating == 1:
            pair[0] += 1
        elif rating == -1:
            pair[1] += 1
    return {tid: (vals[0], vals[1]) for tid, vals in counts.items()}


async def apply_suggestion_feedback(
    session: AsyncSession,
    log_id: int,
    rating: int,
) -> dict[str, object]:
    """Record 'Good suggestion' (+1) or 'Bad suggestion' (-1) for a handoff recommendation."""
    if rating not in (1, -1):
        raise ValueError("Suggestion rating must be +1 or -1.")

    log_entry = await session.get(ExecutionLog, log_id)
    if log_entry is None:
        raise LookupError(f"ExecutionLog with id={log_id} not found.")

    log_entry.suggestion_rating = rating
    await session.commit()

    stats = await get_learned_tool_stats(
        session,
        log_entry.task_subject or "general",
        log_entry.task_domain or "theory/explanation",
    )
    tid = log_entry.recommended_tool_id
    combo_total = sum(stats.get(tid, (0, 0))) if tid else 0

    return {
        "log_id": log_id,
        "suggestion_rating": rating,
        "subject": log_entry.task_subject,
        "domain": log_entry.task_domain,
        "tool_id": tid,
        "combo_rating_count": combo_total,
        "message": (
            f"Recorded {'Good' if rating == 1 else 'Bad'} suggestion rating"
            + (f" ({combo_total} total ratings for this combo)." if combo_total else ".")
        ),
    }
