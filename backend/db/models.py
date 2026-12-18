"""SQLAlchemy ORM models for ExecutionLog, SystemState, and BanditPosterior."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for Polymorphic Intelligence models."""


class ExecutionLog(Base):
    """Anonymized telemetry record for each inference request (no raw prompt stored)."""

    __tablename__ = "execution_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    session_id: Mapped[str] = mapped_column(String(64), default="default", nullable=False)
    prompt_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    token_count_in: Mapped[int] = mapped_column(Integer, nullable=False)
    token_count_out: Mapped[int] = mapped_column(Integer, nullable=False)
    feature_vector: Mapped[dict[str, float]] = mapped_column(JSON, default=dict, nullable=False)
    complexity_score: Mapped[float] = mapped_column(Float, nullable=False)
    theta_route: Mapped[float] = mapped_column(Float, nullable=False)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    strict_privacy: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    privacy_entities: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    selected_model: Mapped[str] = mapped_column(String(128), nullable=False)
    tier: Mapped[str] = mapped_column(String(32), nullable=False)
    routing_reason: Mapped[str] = mapped_column(Text, nullable=False)
    fallback_triggered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    validation_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    low_confidence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    estimated_savings_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    estimated_savings_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    user_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    override_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    task_subject: Mapped[str | None] = mapped_column(String(64), nullable=True)
    task_domain: Mapped[str | None] = mapped_column(String(64), nullable=True)
    handled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    handoff_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recommended_tool_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    suggestion_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)


class SystemState(Base):
    """Persistent OS kernel state storing dynamic theta_route calibration."""

    __tablename__ = "system_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    theta_route: Mapped[float] = mapped_column(Float, default=0.55, nullable=False)
    total_feedback_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class BanditPosterior(Base):
    """Thompson Sampling Beta(alpha, beta) posteriors per complexity bucket and route tier."""

    __tablename__ = "bandit_posteriors"
    __table_args__ = (UniqueConstraint("bucket", "route_tier", name="uq_bucket_tier"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bucket: Mapped[str] = mapped_column(String(32), nullable=False)
    route_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    alpha: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    beta: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
