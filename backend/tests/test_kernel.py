"""Comprehensive Pytest suite covering Tasks 1 & 2, routing, fallback, and threshold updates."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.core.complexity import estimate_complexity
from backend.core.config import ModelResponse, settings
from backend.core.preprocessor import PromptBufferExceededError, preprocess_prompt
from backend.core.privacy_guard import redact_pii, scan_privacy
from backend.core.registry import SystemRegistrySnapshot
from backend.core.router import compute_effective_theta, route_request
from backend.core.synthesizer import synthesize_response, validate_output
from backend.db.database import close_db, init_db
from backend.main import app


def _dummy_registry(with_larger_local: bool = True) -> SystemRegistrySnapshot:
    return SystemRegistrySnapshot(
        ollama_online=True,
        available_local_models=["phi3:mini", "llama3.2:3b"] if with_larger_local else ["phi3:mini"],
        available_cloud_providers=["groq"],
        masked_endpoints=[],
        preferred_local_model="phi3:mini",
        largest_local_model="llama3.2:3b" if with_larger_local else "phi3:mini",
        preferred_cloud_provider="groq",
        preferred_cloud_model="openai/gpt-oss-120b",
        cpu_percent=12.0,
        ram_percent=42.0,
        ram_used_gb=6.7,
        ram_total_gb=16.0,
        ram_available_gb=9.3,
        local_load=0.28,
    )


def test_preprocessor_normalization_and_buffer_limit():
    raw = "  Convert   2026-12-15\x00   to   DD/MM/YYYY  "
    res = preprocess_prompt(raw)
    assert "\x00" not in res.normalized_text
    assert res.normalized_text == "Convert 2026-12-15 to DD/MM/YYYY"
    assert res.token_count > 0
    assert len(res.prompt_sha256) == 64

    huge = "word " * 9000
    with pytest.raises(PromptBufferExceededError):
        preprocess_prompt(huge, max_tokens=500)

    chunked = preprocess_prompt(huge, max_tokens=500, allow_chunking=True)
    assert chunked.was_chunked is True
    assert len(chunked.chunks) > 1


def test_task2_ner_privacy_guard_20_pii_and_20_non_pii_precision_recall():
    pii_prompts = [
        "Review medical chart for Rahul Verma",
        "Draft an email to alice.sharma@example.com about onboarding.",
        "Call +91 9876543210 regarding invoice #44.",
        "Use api_key = sk-proj-abc1234567890XYZ987654321 in staging.",
        "Database password=SuperSecretPass123! must be rotated.",
        "Verify Aadhaar 2345 6789 0123 for the KYC step.",
        "Check Indian PAN ABCDE1234F on this tax slip.",
        "This memo is CONFIDENTIAL and NDA protected.",
        "Summarize patient discharge summary for Neha Sharma.",
        "Send travel itinerary for Nisha Deshmukh to Pune.",
        "Inspect AWS_KEY=AKIAIOSFODNN7EXAMPLE in the repo.",
        "Format callback reminder for Dr. Kavita Rao at +1 (415) 555-0192.",
        "Verify GitHub token ghp_1234567890abcdefghijklmnopqr.",
        "Prepare interview notes for candidate Aditya Narayan in Chennai.",
        "Review payroll update for Siddharth Malhotra in Mumbai.",
        "Validate webhook header Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.",
        "Check SSH private key -----BEGIN RSA PRIVATE KEY-----.",
        "Summarize internal audit marked STRICTLY PRIVATE for Zenith FinTech Ltd.",
        "Draft reminder to marcus.vance@example.org for tomorrow.",
        "Review lab report for Vivek Oberoi showing normal hemoglobin.",
    ]

    non_pii_prompts = [
        "Convert 2026-12-15 to DD/MM/YYYY format.",
        "Turn 98.6 degrees Fahrenheit into Celsius.",
        "Convert 1500 milliseconds to seconds.",
        "Sort these tags alphabetically: docker, redis, postgres, nginx.",
        "Expand the acronym ACID in database systems.",
        "Write a Python function to check if a string is a palindrome.",
        "Show a SQL query that selects all active users.",
        "Write a CSS rule to center a div using Flexbox.",
        "Explain what a Python ContextVar is in two sentences.",
        "If a train travels at 60 km/h for 2.5 hours, how far does it travel?",
        "Solve for x: 4x - 9 = 2x + 11.",
        "Why does ice float on liquid water?",
        "Which data structure guarantees FIFO ordering?",
        "Prove by mathematical induction that the sum of first n odd integers is n^2.",
        "Compare L1 Lasso vs L2 Ridge regularization geometrically.",
        "Design a distributed rate-limiting service using Redis and consistent hashing.",
        "Architect a multi-region payment ledger with idempotency keys and Saga orchestration.",
        "Write a Redis Lua script implementing a sliding-window rate limiter.",
        "What HTTP status code means Too Many Requests?",
        "Convert binary 101101 to decimal.",
    ]

    assert len(pii_prompts) >= 20
    assert len(non_pii_prompts) >= 20

    tp = fp = tn = fn = 0
    for prompt in pii_prompts:
        res = scan_privacy(prompt)
        if res.sensitive:
            tp += 1
        else:
            fn += 1

    for prompt in non_pii_prompts:
        res = scan_privacy(prompt)
        if res.sensitive:
            fp += 1
        else:
            tn += 1

    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    assert precision >= 0.90, f"Expected precision >= 0.90, got {precision:.3f} (fp={fp})"
    assert recall >= 0.95, f"Expected recall >= 0.95, got {recall:.3f} (fn={fn})"

    # Explicit check for unlabeled PII & redaction format
    med = scan_privacy("Review medical chart for Rahul Verma")
    assert med.sensitive is True
    assert "PERSON" in med.entities
    assert med.redacted_text == "Review medical chart for [NAME]"

    masked, ents = redact_pii("Call +91 9876543210 or email alice@acme.in for Rahul Verma")
    assert "[PHONE]" in masked
    assert "[EMAIL]" in masked
    assert "[NAME]" in masked
    assert "alice@acme.in" not in masked
    assert set(["PHONE", "EMAIL", "PERSON"]).issubset(set(ents))


def test_five_feature_complexity_scoring_and_dynamic_theta():
    simple = estimate_complexity("Convert 2026-12-15 to DD/MM/YYYY format.")
    assert 0.0 <= simple.score < 0.35
    assert set(simple.as_vector_dict().keys()) == {"L", "R", "K", "S", "D"}

    complex_prompt = (
        "Design and architect a fault-tolerant distributed rate-limiting service using Redis "
        "and consistent hashing. Analyze latency vs. consistency trade-offs, prove safety under "
        "network partitions, optimize memory overhead, and return a JSON schema plus Python code:\n"
        "```python\ndef limit(key: str) -> bool:\n    pass\n```"
    )
    high = estimate_complexity(complex_prompt)
    assert 0.65 <= high.score <= 1.0
    assert high.score > settings.DEFAULT_THETA_ROUTE

    low_load_theta = compute_effective_theta(0.55, cost_pressure=1.0, local_load=0.0)
    high_load_theta = compute_effective_theta(0.55, cost_pressure=0.0, local_load=1.0)
    assert low_load_theta > 0.55
    assert high_load_theta < 0.55


def test_task1_privacy_safe_fallback_never_calls_cloud_and_logs_consent():
    reg = _dummy_registry(with_larger_local=True)
    clean = scan_privacy("Return JSON for 2026-12-15")
    routing = route_request(0.20, 0.55, clean, reg)

    bad_local = ModelResponse(
        text="{broken_json",
        model_name="phi3:mini",
        tier="local_slm",
        tokens_in=10,
        tokens_out=5,
        latency_ms=15.0,
        cost_usd=0.0,
        cost_inr=0.0,
        is_mock=False,
    )
    bad_local_retry = ModelResponse(
        text="Partial unformatted answer",
        model_name="llama3.2:3b",
        tier="local_slm",
        tokens_in=10,
        tokens_out=5,
        latency_ms=20.0,
        cost_usd=0.0,
        cost_inr=0.0,
        is_mock=False,
    )
    good_local_retry = ModelResponse(
        text='{"date": "15/12/2026"}',
        model_name="llama3.2:3b",
        tier="local_slm",
        tokens_in=10,
        tokens_out=8,
        latency_ms=22.0,
        cost_usd=0.0,
        cost_inr=0.0,
        is_mock=False,
    )
    good_cloud = ModelResponse(
        text='{"date": "15/12/2026"}',
        model_name="openai/gpt-oss-120b",
        tier="cloud_llm",
        tokens_in=10,
        tokens_out=8,
        latency_ms=55.0,
        cost_usd=0.00001,
        cost_inr=0.0008,
        is_mock=False,
    )

    # 1. Non-sensitive failure -> escalates to Cloud automatically
    with (
        patch("backend.core.synthesizer.local_ollama.generate_local", new=AsyncMock(return_value=bad_local)),
        patch("backend.core.synthesizer.cloud_llms.generate_cloud", new=AsyncMock(return_value=good_cloud)) as cloud_mock,
    ):
        result = asyncio.run(synthesize_response("Return JSON", routing, clean, expect_json=True))
        assert result.fallback_triggered is True
        assert result.response.tier == "cloud_llm"
        assert result.low_confidence is False
        assert cloud_mock.await_count == 1

    # 2. Sensitive prompt + local failure -> retries ONCE on larger local model, NEVER calls Cloud
    pii = scan_privacy("Return JSON for Rahul Verma at john@doe.com")
    assert pii.sensitive is True
    pii_routing = route_request(0.20, 0.55, pii, reg, model_override="cloud_llm")
    assert pii_routing.selected_tier == "local_slm"
    assert "Stayed local: sensitive data" in pii_routing.routing_reason

    # Pick a distinct primary vs larger fallback local model for retry test
    pii_routing_distinct = pii_routing.__class__(
        selected_tier="local_slm",
        selected_model="phi3:mini",
        fallback_local_model="llama3.2:3b",
        cloud_provider="groq",
        routing_reason=pii_routing.routing_reason,
        privacy_override=True,
        manual_override=False,
    )
    with (
        patch(
            "backend.core.synthesizer.local_ollama.generate_local",
            new=AsyncMock(side_effect=[bad_local, good_local_retry]),
        ) as local_mock,
        patch("backend.core.synthesizer.cloud_llms.generate_cloud", new=AsyncMock(return_value=good_cloud)) as cloud_mock,
    ):
        res_retry = asyncio.run(
            synthesize_response("Return JSON for Rahul Verma", pii_routing_distinct, pii, expect_json=True)
        )
        assert res_retry.response.tier == "local_slm"
        assert res_retry.response.model_name == "llama3.2:3b"
        assert res_retry.fallback_triggered is True
        assert res_retry.low_confidence is False
        assert "Stayed local: sensitive data" in res_retry.final_routing_reason
        assert local_mock.await_count == 2
        assert cloud_mock.call_count == 0

    # 3. Sensitive prompt + local retry ALSO fails -> returns best local answer with low_confidence=True, cloud call_count == 0
    with (
        patch(
            "backend.core.synthesizer.local_ollama.generate_local",
            new=AsyncMock(side_effect=[bad_local, bad_local_retry]),
        ) as local_mock,
        patch("backend.core.synthesizer.cloud_llms.generate_cloud", new=AsyncMock(return_value=good_cloud)) as cloud_mock,
    ):
        res_low = asyncio.run(
            synthesize_response("Return JSON for Rahul Verma", pii_routing_distinct, pii, expect_json=True)
        )
        assert res_low.response.tier == "local_slm"
        assert res_low.response.text == "Partial unformatted answer"
        assert res_low.low_confidence is True
        assert res_low.validation_passed is False
        assert "Stayed local: sensitive data" in res_low.final_routing_reason
        assert local_mock.await_count == 2
        assert cloud_mock.call_count == 0


def test_output_validator():
    ok, err = validate_output('```json\n{"status": "ok"}\n```', expect_json=True)
    assert ok is True and err is None

    bad_fence, err_fence = validate_output("```python\ndef foo():\n    return 1")
    assert bad_fence is False
    assert "Unbalanced" in (err_fence or "")

    bad_json, err_json = validate_output("{not valid json", expect_json=True)
    assert bad_json is False
    assert "Invalid JSON" in (err_json or "")


def test_end_to_end_api_redacted_consent_and_feedback(tmp_path: Path):
    db_file = tmp_path / "test_kernel.db"
    sqlite_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    async def _setup():
        await close_db()
        await init_db(force_sqlite_url=sqlite_url)

    mock_cloud = ModelResponse(
        text="Redacted architectural analysis complete.",
        model_name="openai/gpt-oss-120b",
        tier="cloud_llm",
        tokens_in=20,
        tokens_out=15,
        latency_ms=42.0,
        cost_usd=0.0001,
        cost_inr=0.008,
        is_mock=True,
    )
    mock_local = ModelResponse(
        text="15/12/2026",
        model_name="phi3:mini",
        tier="local_slm",
        tokens_in=12,
        tokens_out=5,
        latency_ms=18.0,
        cost_usd=0.0,
        cost_inr=0.0,
        is_mock=True,
    )

    with (
        patch("backend.main.init_db", side_effect=_setup),
        patch("backend.api.routes.get_system_registry", new=AsyncMock(return_value=_dummy_registry())),
        patch("backend.core.synthesizer.local_ollama.generate_local", new=AsyncMock(return_value=mock_local)),
        patch("backend.core.synthesizer.cloud_llms.generate_cloud", new=AsyncMock(return_value=mock_cloud)) as cloud_mock,
    ):
        with TestClient(app) as client:
            # 1. Simple query -> Local SLM
            r1 = client.post("/api/query", json={"prompt": "Convert 2026-12-15 to DD/MM/YYYY format"})
            assert r1.status_code == 200
            d1 = r1.json()
            assert d1["telemetry"]["tier"] == "local_slm"
            assert cloud_mock.call_count == 0
            local_log_id = d1["log_id"]

            # 2. Sensitive PII query without consent -> stays local, cloud call_count remains 0
            r2 = client.post(
                "/api/query",
                json={
                    "prompt": "Review medical chart for Rahul Verma at dev@corp.in",
                    "model_override": "cloud_llm",
                },
            )
            assert r2.status_code == 200
            d2 = r2.json()
            assert d2["telemetry"]["is_sensitive"] is True
            assert d2["telemetry"]["tier"] == "local_slm"
            assert "Stayed local: sensitive data" in d2["telemetry"]["routing_reason"]
            assert cloud_mock.call_count == 0

            # 3. Sensitive PII query WITH user consent -> sends ONLY redacted prompt & logs consent
            r3 = client.post(
                "/api/query",
                json={
                    "prompt": "Design system for Rahul Verma (+91 9876543210, alice@acme.in) using Redis",
                    "allow_redacted_cloud_consent": True,
                    "model_override": "cloud_llm",
                },
            )
            assert r3.status_code == 200
            d3 = r3.json()
            assert d3["telemetry"]["tier"] == "cloud_llm"
            assert d3["telemetry"]["consent_given"] is True
            assert d3["telemetry"]["redacted_for_cloud"] is True
            sent_prompt = cloud_mock.await_args.kwargs["prompt"]
            assert "Rahul Verma" not in sent_prompt
            assert "alice@acme.in" not in sent_prompt
            assert "9876543210" not in sent_prompt
            assert "[NAME]" in sent_prompt and "[EMAIL]" in sent_prompt and "[PHONE]" in sent_prompt

            # 4. Feedback +1 on Local SLM -> theta_base increases 0.55 -> 0.56
            fb_up = client.post("/api/feedback", json={"log_id": local_log_id, "rating": 1})
            assert fb_up.status_code == 200
            assert fb_up.json()["theta_before"] == 0.55
            assert fb_up.json()["theta_after"] == 0.56
