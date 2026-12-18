"""Tests for capability_map.json validation, recommend_tool(), learned re-ranking, and handoff flow."""

from __future__ import annotations

import copy
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.core.config import ModelResponse
from backend.core.recommender import (
    classify_task,
    get_capability_map,
    recommend_tool,
    validate_capability_map,
)
from backend.core.registry import SystemRegistrySnapshot
from backend.db.database import close_db, init_db
from backend.main import app


def _dummy_registry() -> SystemRegistrySnapshot:
    return SystemRegistrySnapshot(
        ollama_online=True,
        available_local_models=["phi3:mini", "llama3.2:3b"],
        available_cloud_providers=["groq"],
        masked_endpoints=[],
        preferred_local_model="phi3:mini",
        largest_local_model="llama3.2:3b",
        preferred_cloud_provider="groq",
        preferred_cloud_model="openai/gpt-oss-120b",
        cpu_percent=10.0,
        ram_percent=40.0,
        ram_used_gb=6.4,
        ram_total_gb=16.0,
        ram_available_gb=9.6,
        local_load=0.25,
    )


def test_capability_map_all_referenced_tool_ids_exist_and_valid():
    cap = get_capability_map()
    tools = cap["tools"]
    assert len(tools) >= 70

    for tid in cap["fallback"]:
        assert tid in tools
    for domain, ids in cap["domain_defaults"].items():
        assert len(ids) <= 6
        for tid in ids:
            assert tid in tools, f"Unknown tool {tid} in domain_defaults[{domain}]"
    for subj, dom_map in cap["subject_overrides"].items():
        for domain, ids in dom_map.items():
            assert len(ids) <= 6
            for tid in ids:
                assert tid in tools, f"Unknown tool {tid} in subject_overrides[{subj}][{domain}]"
    for domain, ids in cap["media_domains"].items():
        assert len(ids) <= 6
        for tid in ids:
            assert tid in tools, f"Unknown tool {tid} in media_domains[{domain}]"

    # Fail loudly on unknown tool id
    broken = copy.deepcopy(cap)
    broken["fallback"].append("non_existent_tool_xyz")
    with pytest.raises(ValueError, match="Unknown tool id"):
        validate_capability_map(broken)


def test_sensitive_prompt_returns_stay_on_device_with_no_alternatives():
    rec = recommend_tool(subject="finance", domain="spreadsheet", sensitive=True)
    assert rec["name"] == "Stay on-device"
    assert rec["reason"] == "Sensitive data should not leave your machine"
    assert rec["source"] == "privacy_rule"
    assert rec["alternatives"] == []


def test_subject_overrides_and_unknown_fallback():
    fin = recommend_tool(subject="finance", domain="spreadsheet", sensitive=False)
    assert fin["name"] == "Claude for Excel"
    assert fin["source"] == "capability_map"
    assert len(fin["alternatives"]) == 2

    cod = recommend_tool(subject="coding", domain="code", sensitive=False)
    assert cod["name"] == "Claude Code"
    assert cod["source"] == "capability_map"

    unk = recommend_tool(subject="unknown_subject", domain="unknown_domain", sensitive=False)
    assert unk["name"] == "ChatGPT"
    assert [a["name"] for a in unk["alternatives"]] == ["Claude", "Gemini"]


def test_classify_task_media_always_handoff_unsupported():
    for prompt, expected_domain in [
        ("Generate an image of a futuristic server room at sunset.", "image"),
        ("Create a video clip of a robot typing on a keyboard.", "video"),
        ("Generate audio voiceover for this 30-second product intro.", "audio"),
        ("Build a Zapier workflow connecting Typeform to Slack.", "automation"),
    ]:
        cls = classify_task(prompt)
        assert cls.domain == expected_domain
        assert cls.handled is False
        assert cls.handoff_reason == "UNSUPPORTED"

    ppt_cls = classify_task("generate a full ppt")
    assert ppt_cls.domain == "presentation"
    assert ppt_cls.handled is False
    assert ppt_cls.handoff_reason == "FILE_OUTPUT"
    ppt_rec = recommend_tool(ppt_cls.subject, ppt_cls.domain, sensitive=False)
    assert ppt_rec["name"] == "Gamma"

    # Typo / missing space and concise PPT phrasing should also trigger Gamma handoff
    for ppt_prompt in ("generateppt on nasa apollo 13 mission", "ppt on nasa apollo 13 mission"):
        typo_cls = classify_task(ppt_prompt)
        assert typo_cls.domain == "presentation"
        assert typo_cls.handled is False
        assert typo_cls.handoff_reason == "FILE_OUTPUT"
        typo_rec = recommend_tool(typo_cls.subject, typo_cls.domain, sensitive=False, prompt=ppt_prompt)
        assert typo_rec["name"] == "Gamma"

    # Short prompts whose backend work is heavy/difficult -> TOO_HARD / FILE_OUTPUT handoffs
    for prompt, exp_subj, exp_dom, exp_tool in [
        ("build a full stack e-commerce app", "coding", "code", "Claude Code"),
        ("create a financial DCF model", "finance", "spreadsheet", "Claude for Excel"),
        ("generate a flowchart diagram", "general", "diagram", "Napkin AI"),
        ("build a Power BI dashboard", "data-analysis", "analysis", "Julius AI"),
    ]:
        cls = classify_task(prompt)
        assert cls.handled is False
        assert cls.subject == exp_subj
        assert cls.domain == exp_dom
        rec = recommend_tool(cls.subject, cls.domain, sensitive=False)
        assert rec["name"] == exp_tool


def test_learned_reranking_after_10_ratings_unit_and_api(tmp_path: Path):
    # Unit test for Beta(1+good, 1+bad) re-ranking
    # Under default capability_map, coding+code -> 1st claude_code, 2nd github_copilot
    below_threshold = {"claude_code": (1, 8)}  # 9 ratings < 10 -> still capability_map
    rec_pre = recommend_tool("coding", "code", sensitive=False, learned_stats=below_threshold)
    assert rec_pre["name"] == "Claude Code"
    assert rec_pre["source"] == "capability_map"

    at_threshold = {"claude_code": (1, 9), "github_copilot": (9, 1)}  # >= 10 ratings -> learned
    rec_post = recommend_tool("coding", "code", sensitive=False, learned_stats=at_threshold)
    assert rec_post["name"] == "GitHub Copilot"
    assert rec_post["source"] == "learned"
    assert rec_post["rating_count"] == 10

    # End-to-end API test: handled==True never returns recommendation; handoff learns after 10 ratings
    db_file = tmp_path / "test_handoff.db"
    sqlite_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    async def _setup():
        await close_db()
        await init_db(force_sqlite_url=sqlite_url)

    mock_local = ModelResponse(
        text="15/12/2026",
        model_name="phi3:mini",
        tier="local_slm",
        tokens_in=10,
        tokens_out=4,
        latency_ms=12.0,
        cost_usd=0.0,
        cost_inr=0.0,
        is_mock=True,
    )

    with (
        patch("backend.main.init_db", side_effect=_setup),
        patch("backend.api.routes.get_system_registry", new=AsyncMock(return_value=_dummy_registry())),
        patch("backend.core.synthesizer.local_ollama.generate_local", new=AsyncMock(return_value=mock_local)),
    ):
        with TestClient(app) as client:
            # Handled query -> recommendation must be None
            ok_res = client.post("/api/query", json={"prompt": "Convert 2026-12-15 to DD/MM/YYYY"})
            assert ok_res.status_code == 200
            assert ok_res.json()["handled"] is True
            assert ok_res.json()["recommendation"] is None

            # Handoff image query -> UNSUPPORTED, Midjourney first, then submit 10 bad ratings for Midjourney
            for _ in range(10):
                q = client.post(
                    "/api/query",
                    json={"prompt": "Generate an image of a minimalist circuit board."},
                )
                assert q.status_code == 200
                qd = q.json()
                assert qd["handled"] is False
                assert qd["handoff_reason"] == "UNSUPPORTED"
                fb = client.post(
                    "/api/suggestion-feedback",
                    json={"log_id": qd["log_id"], "rating": -1},
                )
                assert fb.status_code == 200

            # 11th query should re-rank Adobe Firefly ahead of Midjourney with source == "learned"
            q11 = client.post(
                "/api/query",
                json={"prompt": "Generate an image of a minimalist circuit board."},
            )
            assert q11.status_code == 200
            rec11 = q11.json()["recommendation"]
            assert rec11["source"] == "learned"
            assert rec11["name"] == "Adobe Firefly"
            assert rec11["rating_count"] == 10
            assert rec11["tailored_prompt"]
            assert "Adobe Firefly" in rec11["tailored_prompt"]


def test_tailored_prompt_generation_and_privacy_rule():
    ppt = recommend_tool(
        "business",
        "presentation",
        sensitive=False,
        prompt="generate a full ppt on EV battery trends",
    )
    assert ppt["name"] == "Gamma"
    assert ppt["tailored_prompt"]
    assert "Gamma" in ppt["tailored_prompt"]
    assert "generate a full ppt on EV battery trends" in ppt["tailored_prompt"]
    assert "slides" in ppt["tailored_prompt"].lower()

    excel = recommend_tool(
        "finance",
        "spreadsheet",
        sensitive=False,
        prompt="create a financial DCF model",
    )
    assert excel["name"] == "Claude for Excel"
    assert excel["tailored_prompt"]
    assert "Claude for Excel" in excel["tailored_prompt"]
    assert "Inputs_Assumptions" in excel["tailored_prompt"]

    code = recommend_tool(
        "coding",
        "code",
        sensitive=False,
        prompt="build a full stack e-commerce app",
    )
    assert code["name"] == "Claude Code"
    assert code["tailored_prompt"]
    assert "Claude Code" in code["tailored_prompt"]

    # Privacy invariant: sensitive prompts never get an external tailored_prompt
    priv = recommend_tool(
        "finance",
        "spreadsheet",
        sensitive=True,
        prompt="Build spreadsheet with rahul@acme.in salary",
    )
    assert priv["name"] == "Stay on-device"
    assert priv["tailored_prompt"] is None


def test_70_plus_task_specializations_and_llm_routing():
    cap = get_capability_map()
    specs = cap.get("task_specializations", {})
    assert len(specs) >= 70
    tools = cap["tools"]
    for tkey, ids in specs.items():
        assert len(ids) <= 6
        for tid in ids:
            assert tid in tools, f"Unknown tool {tid} in task_specializations[{tkey}]"

    sample_cases = [
        ("Run private offline LLM inference via Ollama", "Ollama"),
        ("Prove this competitive programming DP Olympiad theorem", "DeepSeek"),
        ("Handle multilingual code translation across Chinese docs", "Qwen"),
        ("Check real-time X trends on AI chips", "Grok"),
        ("Run cited web research on solid-state batteries", "Perplexity"),
        ("Build a Microsoft Copilot M365 tenant summary", "Microsoft Copilot"),
        ("Create a study notebook from sources with audio overview", "NotebookLM"),
        ("Do a multi-file Cursor IDE edit across services", "Cursor"),
        ("Generate a shadcn React UI component", "v0"),
        ("Translate our product manual to German", "DeepL"),
        ("Compose an AI song with vocals for a launch trailer", "Suno"),
        ("Build a self-hosted AI agent workflow in n8n", "n8n"),
        ("Create an AWS network architecture ERD", "Lucidchart AI"),
        ("Run differential diagnosis guidelines lookup", "OpenEvidence"),
        ("pdf on elon musk new tech", "Adobe Acrobat AI Assistant"),
        ("generatepdf on nasa apollo 13", "Adobe Acrobat AI Assistant"),
        ("Summarize this pdf contract clauses", "ChatPDF"),
    ]
    for prompt, expected_tool in sample_cases:
        cls = classify_task(prompt)
        assert cls.handled is False, f"Expected handoff for {prompt!r}"
        rec = recommend_tool(
            subject=cls.subject,
            domain=cls.domain,
            sensitive=False,
            prompt=prompt,
            task_key=cls.task_key,
        )
        assert rec["name"] == expected_tool, f"{prompt!r} -> {rec['name']} != {expected_tool}"

    # Sensitive specialized request still locks on-device
    locked = recommend_tool(
        subject="coding",
        domain="code",
        sensitive=True,
        prompt="Prove this DP theorem for Rahul Verma",
        task_key="competitive_algorithmic_proof",
    )
    assert locked["name"] == "Stay on-device"
    assert locked["alternatives"] == []
    assert locked["tailored_prompt"] is None
