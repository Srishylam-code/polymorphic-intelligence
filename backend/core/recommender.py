"""Task classification, capability map validation, and learned tool recommendation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

CAPABILITY_MAP_PATH = Path(__file__).resolve().parents[1] / "config" / "capability_map.json"

ALLOWED_DOMAINS: tuple[str, ...] = (
    "spreadsheet",
    "word document",
    "presentation",
    "theory/explanation",
    "code",
    "diagram",
    "email/letter",
    "report",
    "analysis",
    "image",
    "video",
    "audio",
    "automation",
)

ALLOWED_SUBJECTS: tuple[str, ...] = (
    "coding",
    "finance",
    "business",
    "math",
    "science",
    "legal",
    "medical",
    "writing",
    "data-analysis",
    "education",
    "general",
)

MEDIA_DOMAINS: frozenset[str] = frozenset({"image", "video", "audio", "automation"})

HandoffReasonCode = Literal[
    "FILE_OUTPUT",
    "VALIDATION_FAILED",
    "TOO_HARD",
    "UNSUPPORTED",
    "OUT_OF_CONTEXT",
]


@dataclass(frozen=True)
class TaskClassification:
    """Classified subject, domain, and whether the local/cloud text router can handle it."""

    subject: str
    domain: str
    handled: bool
    handoff_reason: HandoffReasonCode | None = None
    task_key: str | None = None


def validate_capability_map(data: dict[str, Any]) -> dict[str, Any]:
    """Validate capability_map.json schema, references, enums, and best_for constraints."""
    required_top = ("meta", "fallback", "tools", "domain_defaults", "subject_overrides", "media_domains")
    for key in required_top:
        if key not in data:
            raise ValueError(f"capability_map.json missing top-level key: {key!r}")

    tools = data["tools"]
    if not isinstance(tools, dict) or not tools:
        raise ValueError("capability_map.json 'tools' must be a non-empty object.")

    for tool_id, info in tools.items():
        for field_name in ("name", "vendor", "kind", "best_for"):
            if not info.get(field_name):
                raise ValueError(f"Tool {tool_id!r} missing required field {field_name!r}")
        best_for = str(info["best_for"]).strip()
        if len(best_for.split()) > 12:
            raise ValueError(f"Tool {tool_id!r} 'best_for' exceeds 12 words: {best_for!r}")
        if re.search(r"(https?://|\$|₹|\bv\d+\b|\b\d+\.\d+\b)", best_for, re.I):
            raise ValueError(f"Tool {tool_id!r} 'best_for' contains forbidden URL/price/version: {best_for!r}")

    def _check_id_list(ids: list[str], context: str) -> None:
        if not isinstance(ids, list):
            raise ValueError(f"{context} must be a list of tool IDs.")
        if len(ids) > 6:
            raise ValueError(f"{context} exceeds max 6 ranked tools ({len(ids)}).")
        for tid in ids:
            if tid not in tools:
                raise ValueError(f"Unknown tool id {tid!r} referenced in {context}.")

    _check_id_list(data["fallback"], "fallback")

    for domain, ids in data["domain_defaults"].items():
        if domain not in ALLOWED_DOMAINS:
            raise ValueError(f"Unknown domain {domain!r} in domain_defaults.")
        _check_id_list(ids, f"domain_defaults[{domain!r}]")

    for subject, dom_map in data["subject_overrides"].items():
        if subject not in ALLOWED_SUBJECTS:
            raise ValueError(f"Unknown subject {subject!r} in subject_overrides.")
        if not isinstance(dom_map, dict):
            raise ValueError(f"subject_overrides[{subject!r}] must be an object.")
        for domain, ids in dom_map.items():
            if domain not in ALLOWED_DOMAINS:
                raise ValueError(f"Unknown domain {domain!r} in subject_overrides[{subject!r}].")
            _check_id_list(ids, f"subject_overrides[{subject!r}][{domain!r}]")

    for domain, ids in data["media_domains"].items():
        if domain not in MEDIA_DOMAINS:
            raise ValueError(f"Invalid media domain {domain!r} in media_domains.")
        _check_id_list(ids, f"media_domains[{domain!r}]")

    for task_key, ids in data.get("task_specializations", {}).items():
        _check_id_list(ids, f"task_specializations[{task_key!r}]")

    return data


@lru_cache(maxsize=1)
def get_capability_map() -> dict[str, Any]:
    """Load and validate capability_map.json once at startup."""
    if not CAPABILITY_MAP_PATH.is_file():
        raise FileNotFoundError(f"Missing capability map at {CAPABILITY_MAP_PATH}")
    raw = json.loads(CAPABILITY_MAP_PATH.read_text(encoding="utf-8"))
    return validate_capability_map(raw)


def init_capability_map() -> dict[str, Any]:
    """Explicit startup hook to validate capability_map.json and fail loudly on errors."""
    get_capability_map.cache_clear()
    return get_capability_map()


def _detect_subject(lower: str) -> str:
    if any(k in lower for k in ("dcf", "ebitda", "balance sheet", "valuation", "fp&a", "earnings", "revenue model", "finance", "financial", "stock", "portfolio")):
        return "finance"
    if any(k in lower for k in ("contract", "nda", "clause", "statute", "lawsuit", "legal", "deposition", "compliance", "terms of service", "gdpr")):
        return "legal"
    if any(k in lower for k in ("medical", "clinical", "patient", "symptom", "diagnosis", "blood pressure", "hemoglobin", "prescription", "dosage", "therapy")):
        return "medical"
    if any(k in lower for k in ("python", "javascript", "typescript", "sql", "rust", "react", "fastapi", "bug", "debug", "refactor", "function", "code", "git", "docker", "redis", "api")):
        return "coding"
    if any(k in lower for k in ("dataset", "csv", "correlation", "regression", "analytics", "power bi", "kpi", "cohort", "pandas")):
        return "data-analysis"
    if any(k in lower for k in ("integral", "derivative", "theorem", "equation", "matrix", "probability", "induction", "algebra", "calculus", "solve for")):
        return "math"
    if any(k in lower for k in ("crispr", "quantum", "thermodynamic", "molecule", "physics", "biology", "chemistry", "peer-reviewed", "hypothesis")):
        return "science"
    if any(k in lower for k in ("tutor", "homework", "study guide", "lesson plan", "flashcard", "quiz", "student", "classroom")):
        return "education"
    if any(k in lower for k in ("pitch deck", "quarterly", "stakeholder", "roadmap", "go-to-market", "sales", "okr", "business")):
        return "business"
    if any(k in lower for k in ("essay", "blog", "article", "rewrite", "grammar", "proofread", "story", "copywriting")):
        return "writing"
    return "general"


_CREATION_VERBS_RE = re.compile(
    r"\b(?:generate|create|make|build|export|prepare|produce|render|draw|compose)\b"
)

# Specific task-to-LLM/tool rules mapped to task_specializations in capability_map.json
# Checked before generic fallbacks so all major LLMs and specialized tools are directly reachable.
_SPECIALIZED_TASK_RULES: tuple[tuple[re.Pattern[str], str, str, HandoffReasonCode, str], ...] = (
    # Local / Open-weight / Foundation LLMs
    (re.compile(r"\b(?:ollama|pull local model|run local weights|air-?gapped local llm)\b", re.I), "coding", "code", "UNSUPPORTED", "offline_local_weights"),
    (re.compile(r"\b(?:llama\s*3|meta\s+open\s+weights|self-?host\s+llama)\b", re.I), "general", "theory/explanation", "UNSUPPORTED", "local_general_weights"),
    (re.compile(r"\b(?:phi-?3|tiny\s+cpu\s+slm|edge\s+laptop\s+slm)\b", re.I), "general", "theory/explanation", "UNSUPPORTED", "compact_edge_slm"),
    (re.compile(r"\b(?:deepseek|olympiad\s+proof|competitive\s+programming\s+dp|deep\s+math\s+proof)\b", re.I), "math", "theory/explanation", "TOO_HARD", "competitive_algorithmic_proof"),
    (re.compile(r"\b(?:qwen|bilingual\s+chinese\s+coding|multilingual\s+code\s+translation)\b", re.I), "coding", "code", "TOO_HARD", "multilingual_code_translation"),
    (re.compile(r"\b(?:kimi|200k\s+long\s+document|multi-?file\s+book\s+synthesis)\b", re.I), "writing", "report", "TOO_HARD", "long_context_multifile_qa"),
    (re.compile(r"\b(?:le\s+chat|mistral|gdpr\s+eu\s+assistant)\b", re.I), "writing", "email/letter", "UNSUPPORTED", "eu_gdpr_enterprise_draft"),
    (re.compile(r"\b(?:grok|real-?time\s+x\s+trends|breaking\s+social\s+news)\b", re.I), "general", "analysis", "UNSUPPORTED", "realtime_social_trends"),
    (re.compile(r"\b(?:microsoft\s+copilot|m365\s+tenant|sharepoint\s+workplace)\b", re.I), "business", "report", "UNSUPPORTED", "m365_enterprise_grounding"),
    (re.compile(r"\b(?:perplexity|cited\s+web\s+research|live\s+web\s+citations)\b", re.I), "science", "report", "UNSUPPORTED", "cited_web_research"),
    (re.compile(r"\b(?:notebooklm|audio\s+overview|study\s+notebook\s+from\s+sources)\b", re.I), "education", "theory/explanation", "UNSUPPORTED", "source_grounded_study_guide"),
    (re.compile(r"\b(?:meta\s+ai|instagram\s+reel\s+brainstorm)\b", re.I), "general", "theory/explanation", "UNSUPPORTED", "casual_social_brainstorm"),

    # Coding IDEs, Agents & Builders
    (re.compile(r"\b(?:github\s+copilot|pull\s+request\s+review\s+bot|pr\s+diff\s+review)\b", re.I), "coding", "code", "TOO_HARD", "ide_autocomplete_pr"),
    (re.compile(r"\b(?:cursor\s+ide|multi-?file\s+cursor\s+edit|composer\s+repo\s+edit)\b", re.I), "coding", "code", "TOO_HARD", "ide_full_repo_edit"),
    (re.compile(r"\b(?:windsurf|cascade\s+ide\s+flow)\b", re.I), "coding", "code", "TOO_HARD", "ide_flow_edit"),
    (re.compile(r"\b(?:openai\s+codex|autonomous\s+cloud\s+sandbox\s+pr)\b", re.I), "coding", "code", "TOO_HARD", "autonomous_pr_agent"),
    (re.compile(r"\b(?:gemini\s+cli|terminal\s+gemini\s+agent)\b", re.I), "coding", "code", "TOO_HARD", "terminal_code_explore"),
    (re.compile(r"\b(?:replit\s+agent|deploy\s+live\s+on\s+replit)\b", re.I), "coding", "code", "TOO_HARD", "cloud_prototype_deploy"),
    (re.compile(r"\b(?:lovable|prompt-?to-?app\s+saas)\b", re.I), "coding", "code", "TOO_HARD", "fullstack_web_app_saas"),
    (re.compile(r"\b(?:bolt\.new|stackblitz|webcontainer\s+web\s+app)\b", re.I), "coding", "code", "TOO_HARD", "browser_sandbox_app"),
    (re.compile(r"\b(?:v0|shadcn\s+react\s+ui|tailwind\s+component\s+generator)\b", re.I), "coding", "code", "TOO_HARD", "react_ui_component_gen"),
    (re.compile(r"\b(?:devin|autonomous\s+engineering\s+ticket)\b", re.I), "coding", "code", "TOO_HARD", "autonomous_ticket_migration"),
    (re.compile(r"\b(?:jetbrains|intellij|pycharm\s+ai)\b", re.I), "coding", "code", "TOO_HARD", "jetbrains_ide_refactor"),
    (re.compile(r"\b(?:tabnine|air-?gapped\s+ide\s+completion)\b", re.I), "coding", "code", "UNSUPPORTED", "enterprise_airgapped_ide"),
    (re.compile(r"\b(?:amazon\s+q|aws\s+lambda\s+java\s+upgrade|iam\s+cloud\s+migration)\b", re.I), "coding", "code", "TOO_HARD", "aws_cloud_migration"),

    # Spreadsheets, Finance & BI
    (re.compile(r"\b(?:copilot\s+in\s+excel|native\s+excel\s+pivot\s+charts?)\b", re.I), "finance", "spreadsheet", "FILE_OUTPUT", "excel_workbook_charts"),
    (re.compile(r"\b(?:gemini\s+in\s+sheets|google\s+sheets\s+tracker)\b", re.I), "business", "spreadsheet", "FILE_OUTPUT", "google_sheets_tracker"),
    (re.compile(r"\b(?:formula\s+bot|debug\s+nested\s+excel\s+formula)\b", re.I), "finance", "spreadsheet", "UNSUPPORTED", "spreadsheet_formula_fix"),
    (re.compile(r"\b(?:gpt\s+for\s+work|bulk\s+sheets\s+classification)\b", re.I), "data-analysis", "spreadsheet", "UNSUPPORTED", "bulk_sheets_classification"),
    (re.compile(r"\b(?:rows\s+spreadsheet|live\s+api-?connected\s+spreadsheet)\b", re.I), "data-analysis", "spreadsheet", "FILE_OUTPUT", "live_api_spreadsheet"),
    (re.compile(r"\b(?:quadratic|python\s+and\s+sql\s+spreadsheet)\b", re.I), "data-analysis", "spreadsheet", "FILE_OUTPUT", "python_sql_spreadsheet"),
    (re.compile(r"\b(?:shortcut\s+excel|financial\s+keyboard\s+macro)\b", re.I), "finance", "spreadsheet", "UNSUPPORTED", "keyboard_excel_automation"),
    (re.compile(r"\b(?:datarails|fp&?a\s+budget\s+consolidation)\b", re.I), "finance", "spreadsheet", "TOO_HARD", "fpa_budget_consolidation"),
    (re.compile(r"\b(?:dax\s+measures|power\s+bi\s+semantic|copilot\s+in\s+power\s+bi)\b", re.I), "data-analysis", "analysis", "TOO_HARD", "powerbi_dax_semantic"),
    (re.compile(r"\b(?:powerdrill|multi-?file\s+dataset\s+mining)\b", re.I), "data-analysis", "analysis", "TOO_HARD", "multi_file_dataset_mining"),

    # Slides, Design, Docs & Writing
    (re.compile(r"\b(?:copilot\s+in\s+powerpoint|native\s+\.pptx\s+template)\b", re.I), "business", "presentation", "FILE_OUTPUT", "native_powerpoint_deck"),
    (re.compile(r"\b(?:beautiful\.ai|smart\s+auto-?layout\s+slides)\b", re.I), "business", "presentation", "FILE_OUTPUT", "branded_exec_slides"),
    (re.compile(r"\b(?:investor\s+pitch\s+deck|seed\s+round\s+pitch|pitch\.com)\b", re.I), "business", "presentation", "FILE_OUTPUT", "investor_pitch_deck"),
    (re.compile(r"\b(?:plus\s+ai|google\s+slides\s+add-?on)\b", re.I), "business", "presentation", "FILE_OUTPUT", "google_slides_addon"),
    (re.compile(r"\b(?:canva|social\s+media\s+poster\s+template|instagram\s+carousel\s+design)\b", re.I), "business", "presentation", "UNSUPPORTED", "marketing_social_graphics"),
    (re.compile(r"\b(?:figma|ui\s+wireframe|clickable\s+prototype\s+screen)\b", re.I), "coding", "diagram", "UNSUPPORTED", "ui_wireframe_prototype"),
    (re.compile(r"\b(?:copilot\s+in\s+word|enterprise\s+word\s+proposal)\b", re.I), "business", "word document", "FILE_OUTPUT", "word_doc_drafting"),
    (re.compile(r"\b(?:chatpdf|summarize\s+(?:this\s+)?pdf|chat\s+with\s+pdf|analyze\s+(?:this\s+)?pdf|extract\s+.*\s+from\s+pdf|pdf\s+summary)\b", re.I), "writing", "report", "UNSUPPORTED", "pdf_qa_summarization"),
    (re.compile(r"(?:\b(?:generate|create|make|build|export|prepare|write|draft)\s+(?:a\s+|an\s+|full\s+|complete\s+)?pdf\b|\bpdf\s+(?:on|about|for|report|document)\b|\.pdf\b)", re.I), "writing", "word document", "FILE_OUTPUT", "pdf_document_creation"),
    (re.compile(r"\b(?:gemini\s+in\s+docs|google\s+docs\s+workspace\s+draft)\b", re.I), "writing", "word document", "FILE_OUTPUT", "google_docs_writing"),
    (re.compile(r"\b(?:notion\s+ai|company\s+wiki\s+knowledge\s+base)\b", re.I), "business", "report", "UNSUPPORTED", "workspace_wiki_notes"),
    (re.compile(r"\b(?:grammarly|tone\s+and\s+grammar\s+polish)\b", re.I), "writing", "email/letter", "UNSUPPORTED", "tone_grammar_proofread"),
    (re.compile(r"\b(?:jasper|brand\s+marketing\s+campaign\s+copy)\b", re.I), "writing", "email/letter", "UNSUPPORTED", "brand_marketing_copy"),
    (re.compile(r"\b(?:deepl|translate\s+.*\s+to\s+(?:german|french|spanish|japanese|italian)|certified\s+translation)\b", re.I), "writing", "word document", "UNSUPPORTED", "certified_european_translation"),

    # Research, Math, Legal, Medical & Finance Intel
    (re.compile(r"\b(?:elicit|systematic\s+literature\s+review\s+matrix)\b", re.I), "science", "report", "TOO_HARD", "academic_literature_matrix"),
    (re.compile(r"\b(?:consensus|peer-?reviewed\s+scientific\s+consensus)\b", re.I), "science", "theory/explanation", "UNSUPPORTED", "scientific_evidence_consensus"),
    (re.compile(r"\b(?:scispace|explain\s+research\s+pdf\s+equations)\b", re.I), "science", "report", "UNSUPPORTED", "pdf_paper_explainer"),
    (re.compile(r"\b(?:wolfram\s+alpha|symbolic\s+integral|exact\s+laplace\s+transform)\b", re.I), "math", "theory/explanation", "UNSUPPORTED", "symbolic_calculus_proof"),
    (re.compile(r"\b(?:khanmigo|socratic\s+step-?by-?step\s+tutor)\b", re.I), "education", "theory/explanation", "UNSUPPORTED", "guided_socratic_tutoring"),
    (re.compile(r"\b(?:harvey|m&a\s+due\s+diligence|draft\s+saas\s+msa\s+legal)\b", re.I), "legal", "word document", "TOO_HARD", "legal_contract_review"),
    (re.compile(r"\b(?:cocounsel|litigation\s+ediscovery|deposition\s+bundle)\b", re.I), "legal", "analysis", "TOO_HARD", "litigation_ediscovery"),
    (re.compile(r"\b(?:openevidence|differential\s+diagnosis\s+guidelines|pubmed\s+clinical)\b", re.I), "medical", "analysis", "UNSUPPORTED", "clinical_medical_decision"),
    (re.compile(r"\b(?:alphasense|sec\s+earnings\s+call\s+transcript|equity\s+research)\b", re.I), "finance", "report", "UNSUPPORTED", "equity_earnings_intel"),

    # Image, Video, Audio, Diagrams & Automation Specialists
    (re.compile(r"\b(?:adobe\s+firefly|commercially\s+safe\s+stock\s+image)\b", re.I), "general", "image", "UNSUPPORTED", "commercial_safe_stock_image"),
    (re.compile(r"\b(?:ideogram|typography\s+poster\s+with\s+exact\s+text)\b", re.I), "general", "image", "UNSUPPORTED", "image_with_exact_typography"),
    (re.compile(r"\b(?:flux\s+lora|custom\s+open-?weight\s+image\s+lora)\b", re.I), "general", "image", "UNSUPPORTED", "open_weight_lora_image"),
    (re.compile(r"\b(?:leonardo\s+ai|game\s+concept\s+art\s+sprites?)\b", re.I), "general", "image", "UNSUPPORTED", "game_concept_sprite_art"),
    (re.compile(r"\b(?:veo|4k\s+realistic\s+cinema\s+video)\b", re.I), "general", "video", "UNSUPPORTED", "realistic_4k_video_scene"),
    (re.compile(r"\b(?:runway|vfx\s+video\s+inpainting|green\s+screen\s+motion)\b", re.I), "general", "video", "UNSUPPORTED", "film_vfx_inpainting_video"),
    (re.compile(r"\b(?:kling\s+ai|high-?motion\s+physics\s+video)\b", re.I), "general", "video", "UNSUPPORTED", "physics_action_video"),
    (re.compile(r"\b(?:heygen|talking\s+head\s+avatar\s+video)\b", re.I), "business", "video", "UNSUPPORTED", "ai_avatar_presenter_video"),
    (re.compile(r"\b(?:synthesia|corporate\s+onboarding\s+training\s+video)\b", re.I), "business", "video", "UNSUPPORTED", "corporate_training_avatar_video"),
    (re.compile(r"\b(?:suno|compose\s+(?:an\s+)?ai\s+song|music\s+track\s+with\s+vocals)\b", re.I), "general", "audio", "UNSUPPORTED", "ai_music_song_vocals"),
    (re.compile(r"\b(?:otter\.ai|transcribe\s+(?:our\s+)?zoom\s+meeting|meeting\s+recording\s+action\s+items)\b", re.I), "business", "audio", "UNSUPPORTED", "meeting_recording_transcript"),
    (re.compile(r"\b(?:miro\s+ai|retrospective\s+whiteboard\s+clustering)\b", re.I), "business", "diagram", "UNSUPPORTED", "collaborative_whiteboard_map"),
    (re.compile(r"\b(?:lucidchart|aws\s+network\s+architecture\s+erd)\b", re.I), "coding", "diagram", "FILE_OUTPUT", "technical_erd_aws_diagram"),
    (re.compile(r"\b(?:make\.com|branching\s+webhook\s+scenario)\b", re.I), "coding", "automation", "UNSUPPORTED", "branching_webhook_automation"),
    (re.compile(r"\b(?:n8n|self-?hosted\s+ai\s+agent\s+workflow)\b", re.I), "coding", "automation", "UNSUPPORTED", "self_hosted_agent_workflow"),
)


def classify_task(
    prompt: str,
    token_count: int = 0,
    max_tokens: int = 8192,
) -> TaskClassification:
    """Classify prompt subject & domain and decide if a handoff is required."""
    # Normalize missing spaces between creation verbs and artifact nouns (e.g. "generateppt")
    lower = re.sub(
        r"\b(generate|create|make|build|export|prepare|produce|render|draw|compose)"
        r"(ppt|pptx|powerpoint|slides?|deck|presentation|excel|xlsx|spreadsheet|workbook|word|docx|doc|pdf|image|logo|poster|video|reel|audio|song|music|diagram|flowchart|erd|app)\b",
        r"\1 \2",
        prompt.lower(),
    )
    subject = _detect_subject(lower)
    has_create_verb = bool(_CREATION_VERBS_RE.search(lower))

    if token_count > max_tokens:
        return TaskClassification(
            subject=subject,
            domain="theory/explanation",
            handled=False,
            handoff_reason="OUT_OF_CONTEXT",
        )

    # 1. Specialized task-to-LLM/tool matches (covers 80 specific external LLMs & tools)
    is_system_design = bool(
        re.search(r"\b(?:architect|system design|pipeline architecture|distributed)\b", lower)
    )
    if not is_system_design:
        for pattern, rule_subj, rule_dom, rule_reason, task_key in _SPECIALIZED_TASK_RULES:
            if pattern.search(lower):
                resolved_subj = rule_subj if rule_subj != "general" or subject == "general" else subject
                return TaskClassification(
                    subject=resolved_subj,
                    domain=rule_dom,
                    handled=False,
                    handoff_reason=rule_reason,
                    task_key=task_key,
                )

    # 2. Media / automation domains (always trigger UNSUPPORTED handoff)
    if not is_system_design:
        if (
            any(p in lower for p in ("midjourney", "photorealistic image", "dall-e"))
            or (has_create_verb and re.search(r"\b(?:image|logo|poster|illustration|artwork|picture)\b", lower))
        ):
            return TaskClassification(subject=subject, domain="image", handled=False, handoff_reason="UNSUPPORTED")
        if (
            any(p in lower for p in ("video clip", "ai avatar video", "talking head video"))
            or (has_create_verb and re.search(r"\b(?:video|animation|reel)\b", lower))
        ):
            return TaskClassification(subject=subject, domain="video", handled=False, handoff_reason="UNSUPPORTED")
        if (
            any(p in lower for p in ("voiceover", "text-to-speech", "transcribe this audio", "mp3"))
            or (has_create_verb and re.search(r"\b(?:audio|song|music|podcast)\b", lower))
        ):
            return TaskClassification(subject=subject, domain="audio", handled=False, handoff_reason="UNSUPPORTED")
        if any(p in lower for p in ("zapier", "n8n workflow", "make.com", "automate slack to", "no-code automation workflow")):
            return TaskClassification(subject=subject, domain="automation", handled=False, handoff_reason="UNSUPPORTED")

    # 2. Native Office / Binary File Output requests (FILE_OUTPUT handoff)
    wants_file_artifact = (
        any(ext in lower for ext in (".xlsx", ".pptx", ".docx"))
        or (
            has_create_verb
            and bool(
                re.search(
                    r"\b(?:ppt|pptx|powerpoint|slides?|slide\s+deck|pitch\s+deck|presentation|excel|spreadsheet|workbook|google\s+sheet|word\s+doc(?:ument)?)\b",
                    lower,
                )
            )
        )
        or any(
            p in lower
            for p in (
                "ppt deck",
                "ppt on ",
                "powerpoint on ",
                "slide deck",
                "pitch deck",
                "presentation deck",
                "presentation on ",
                "excel workbook",
            )
        )
    )

    if re.search(r"\b(?:spreadsheet|excel|workbook|google\s+sheet)\b|\.xlsx\b", lower):
        return TaskClassification(
            subject=subject,
            domain="spreadsheet",
            handled=not wants_file_artifact,
            handoff_reason="FILE_OUTPUT" if wants_file_artifact else None,
        )

    if re.search(r"\b(?:powerpoint|ppt|slide\s+deck|pitch\s+deck|presentation|slides)\b|\.pptx\b", lower):
        return TaskClassification(
            subject=subject,
            domain="presentation",
            handled=not wants_file_artifact,
            handoff_reason="FILE_OUTPUT" if wants_file_artifact else None,
        )

    if re.search(r"\b(?:word\s+document|word\s+doc)\b|\.docx\b", lower):
        return TaskClassification(
            subject=subject,
            domain="word document",
            handled=not wants_file_artifact,
            handoff_reason="FILE_OUTPUT" if wants_file_artifact else None,
        )

    # 3. Heavy / complex end-to-end tasks even when phrased as a short prompt (TOO_HARD handoff)
    if not is_system_design:
        if has_create_verb and re.search(
            r"\b(?:full[- ]?stack|web\s+app|mobile\s+app|saas\s+(?:app|platform)|e-?commerce\s+(?:app|site|website|platform)|complete\s+(?:app|backend|crm|portal)|compiler)\b",
            lower,
        ):
            return TaskClassification(subject="coding", domain="code", handled=False, handoff_reason="TOO_HARD")

        if has_create_verb and re.search(
            r"\b(?:financial(?:\s+dcf)?\s+model|dcf(?:\s+model)?|valuation\s+model|power\s+bi\s+dashboard|budget\s+model)\b",
            lower,
        ):
            fin_subj = "data-analysis" if "power bi" in lower else "finance"
            fin_dom = "analysis" if "power bi" in lower else "spreadsheet"
            return TaskClassification(subject=fin_subj, domain=fin_dom, handled=False, handoff_reason="TOO_HARD")

        if has_create_verb and re.search(
            r"\b(?:diagram|flowchart|erd|sequence\s+diagram|mind\s+map)\b",
            lower,
        ):
            return TaskClassification(subject=subject, domain="diagram", handled=False, handoff_reason="FILE_OUTPUT")

        if (
            re.search(r"\b(?:train\s+(?:a|an)\s+(?:ml|ai|forecasting|detection)?\s*model|100k|million\s+rows|huge\s+dataset)\b", lower)
            or (has_create_verb and "dashboard" in lower)
        ):
            return TaskClassification(subject="data-analysis", domain="analysis", handled=False, handoff_reason="TOO_HARD")

        if has_create_verb and re.search(
            r"\b(?:complete|full|entire)\s+(?:merger\s+contract|legal\s+contract|nda\s+agreement|research\s+report|market\s+report|clinical\s+report)\b",
            lower,
        ):
            dom = "word document" if subject == "legal" else "report"
            return TaskClassification(subject=subject, domain=dom, handled=False, handoff_reason="TOO_HARD")

    # 4. Normal text/code domains handled by our OS kernel
    if any(k in lower for k in ("diagram", "flowchart", "erd", "sequence diagram")):
        domain = "diagram"
    elif any(k in lower for k in ("email", "cover letter", "memo", "out-of-office")):
        domain = "email/letter"
    elif any(k in lower for k in ("report", "executive summary", "audit")):
        domain = "report"
    elif any(k in lower for k in ("analyze", "analysis", "compare", "trade-off", "dataset")):
        domain = "analysis"
    elif subject == "coding" or any(k in lower for k in ("function", "sql", "script", "refactor", "debug", "```")):
        domain = "code"
    else:
        domain = "theory/explanation"

    return TaskClassification(subject=subject, domain=domain, handled=True, handoff_reason=None)


def build_tailored_prompt(
    raw_prompt: str,
    tool_name: str,
    subject: str,
    domain: str,
) -> str:
    """Format a short user request into a structured, tool-ready specification."""
    goal = " ".join((raw_prompt or "").strip().split())
    if not goal:
        goal = f"Create a complete {subject} {domain} deliverable."

    dom = (domain or "").lower()
    subj = (subject or "general").replace("-", " ")

    if dom == "presentation":
        return (
            f"Create a polished presentation for {tool_name}.\n\n"
            f"Topic / Request: {goal}\n"
            f"Domain Context: {subj}\n\n"
            "Requirements:\n"
            "1. Structure: 8-10 slides (Title, Problem/Context, 4-5 Core Content Slides, Data/Case Highlights, Summary & Next Steps).\n"
            "2. Slide Density: Max 3-5 concise bullets per slide; include visual/chart placeholders where quantitative points help.\n"
            "3. Speaker Notes: Add 2-3 brief presenter talking points in the notes for each slide.\n"
            "4. Design: Cohesive executive layout, clear hierarchy, and scannable slide titles framed as key takeaways."
        )
    if dom == "spreadsheet":
        return (
            f"Build a structured spreadsheet workbook in {tool_name}.\n\n"
            f"Objective: {goal}\n"
            f"Subject Area: {subj}\n\n"
            "Workbook Specification:\n"
            "1. Tabs: `Inputs_Assumptions` (hardcoded drivers highlighted), `Model_Calculations` (dynamic formulas only), and `Summary_Dashboard`.\n"
            "2. Formulas: Use transparent dynamic formulas (e.g., SUMIFS, XLOOKUP/INDEX-MATCH, IFERROR) with no hardcoded values inside calculation cells.\n"
            "3. Checks & Sensitivity: Include a balance/reconciliation check row and a sensitivity or scenario comparison table.\n"
            "4. Formatting: Clear units/currency headers, number formatting, and 1-2 summary charts."
        )
    if dom == "word document":
        return (
            f"Draft a complete, well-structured document using {tool_name}.\n\n"
            f"Task: {goal}\n"
            f"Subject Area: {subj}\n\n"
            "Document Outline & Constraints:\n"
            "1. Sections: Title & Metadata, Executive Summary, Core Numbered Sections, Risks/Exceptions, and Actionable Conclusion.\n"
            "2. Tone & Precision: Clear, formal, domain-accurate language tailored to {subj}; flag any assumptions or missing inputs inline with `[VERIFY]`.\n"
            "3. Formatting: Consistent headings, bulleted checklists for obligations/steps, and a concise summary table."
        ).replace("{subj}", subj)
    if dom == "code":
        return (
            f"Design and implement the following software deliverable in {tool_name}.\n\n"
            f"Task: {goal}\n"
            f"Subject Area: {subj}\n\n"
            "Engineering Specification:\n"
            "1. Architecture: Propose a clean directory layout and modular separation of concerns before writing code.\n"
            "2. Core Implementation: Provide complete, production-ready modules, data schemas/interfaces, and explicit input validation.\n"
            "3. Reliability: Handle edge cases, network/IO failures, and configuration via environment variables.\n"
            "4. Verification: Include runnable unit/integration tests and exact setup/run commands."
        )
    if dom == "diagram":
        return (
            f"Generate a clear technical/visual diagram in {tool_name}.\n\n"
            f"Diagram Request: {goal}\n"
            f"Context: {subj}\n\n"
            "Visual Specification:\n"
            "1. Components: Identify every key node, actor, service, or stage with short, unambiguous labels.\n"
            "2. Relationships: Show directional flows/arrows labeled with protocols, actions, or conditions.\n"
            "3. Layout: Group related components into clean swimlanes or bounded containers with minimal crossing lines."
        )
    if dom == "image":
        return (
            f"Create a high-craft image prompt for {tool_name}.\n\n"
            f"Subject & Scene: {goal}\n"
            "Visual Direction:\n"
            "- Composition: Balanced focal point, intentional foreground/background depth.\n"
            "- Lighting & Palette: Natural or dramatic directional lighting with cohesive color harmony.\n"
            "- Style & Framing: Clean editorial/photorealistic or illustrative finish, crisp detail, avoid distorted hands or garbled background text."
        )
    if dom == "video":
        return (
            f"Produce a structured video generation brief for {tool_name}.\n\n"
            f"Concept: {goal}\n"
            "Scene & Motion Specification:\n"
            "1. Duration & Pacing: 3-5 clear beats (Opening Hook, Main Visual Progression, Closing Frame).\n"
            "2. Camera & Motion: Specify smooth camera movement (e.g., slow push-in, tracking shot) and consistent subject appearance.\n"
            "3. Look & Audio: Define lighting, color grade, aspect ratio (16:9 or 9:16), and ambient sound/voiceover cues."
        )
    if dom == "audio":
        return (
            f"Generate an audio/voice production specification for {tool_name}.\n\n"
            f"Request: {goal}\n"
            "Production Notes:\n"
            "1. Style & Tone: Specify vocal warmth/pacing or musical genre, tempo, and instrumentation.\n"
            "2. Structure: Break into Intro, Core Message/Verses, and Clean Outro with natural pause markers.\n"
            "3. Delivery: Crisp articulation, balanced levels, and clear pronunciation notes for specialized terms."
        )
    if dom == "automation":
        return (
            f"Build an automated workflow in {tool_name}.\n\n"
            f"Automation Goal: {goal}\n"
            "Workflow Blueprint:\n"
            "1. Trigger: Define the exact event, webhook, or schedule that starts the run.\n"
            "2. Steps & Data Mapping: List each node/action, field transformations, and conditional branches.\n"
            "3. Guardrails: Add deduplication, retry backoff, error notifications, and a dry-run test case."
        )
    if dom in ("analysis", "report"):
        return (
            f"Produce an in-depth {dom} in {tool_name}.\n\n"
            f"Scope: {goal}\n"
            f"Subject Area: {subj}\n\n"
            "Deliverable Requirements:\n"
            "1. Executive Summary: Lead with the top 3-5 findings and direct answer.\n"
            "2. Evidence & Comparison: Support claims with structured tables, trade-off matrices, or quantitative metrics.\n"
            "3. Limitations & Next Actions: Explicitly state assumptions, gaps, and prioritized recommendations."
        )

    return (
        f"Complete this {subj} task using {tool_name}.\n\n"
        f"Goal: {goal}\n\n"
        "Output Expectations:\n"
        "1. Provide a clear, structured response with logical sections and concrete details.\n"
        "2. State key assumptions and constraints explicitly.\n"
        "3. Finish with actionable next steps or verification checks."
    )


def recommend_tool(
    subject: str,
    domain: str,
    sensitive: bool,
    learned_stats: dict[str, tuple[int, int]] | None = None,
    prompt: str = "",
    task_key: str | None = None,
) -> dict[str, Any]:
    """Recommend best external tool using privacy invariant, capability map, and Beta re-ranking."""
    cap = get_capability_map()
    last_verified = str(cap["meta"]["last_verified"])

    # Hard privacy invariant: never recommend external tools when data is sensitive
    if sensitive:
        return {
            "id": "stay_on_device",
            "name": "Stay on-device",
            "vendor": "Local SLM",
            "reason": "Sensitive data should not leave your machine",
            "source": "privacy_rule",
            "rating_count": 0,
            "alternatives": [],
            "last_verified": last_verified,
            "tailored_prompt": None,
        }

    # Resolve ranked tool IDs: task_specializations -> subject_overrides -> domain_defaults -> media_domains -> fallback
    ranked_ids: list[str] | None = (
        cap.get("task_specializations", {}).get(task_key) if task_key else None
    )
    if not ranked_ids:
        ranked_ids = cap.get("subject_overrides", {}).get(subject, {}).get(domain)
    if not ranked_ids:
        ranked_ids = cap.get("domain_defaults", {}).get(domain)
    if not ranked_ids:
        ranked_ids = cap.get("media_domains", {}).get(domain)
    if not ranked_ids:
        ranked_ids = cap["fallback"]

    ranked_ids = list(ranked_ids)
    tools = cap["tools"]
    min_ratings = int(cap["meta"]["learning"]["min_ratings_to_rerank"])
    stats = learned_stats or {}

    # Check if any tool in this (subject, domain) combo reached >= min_ratings_to_rerank
    source = "capability_map"
    total_ratings_in_combo = sum(g + b for g, b in stats.values())
    has_enough_ratings = any((g + b) >= min_ratings for g, b in stats.values())

    if has_enough_ratings:
        source = "learned"
        indexed = list(enumerate(ranked_ids))

        def _sort_key(pair: tuple[int, str]) -> tuple[float, int]:
            orig_idx, tid = pair
            good, bad = stats.get(tid, (0, 0))
            posterior_mean = (1.0 + good) / (2.0 + good + bad)
            return (-posterior_mean, orig_idx)

        indexed.sort(key=_sort_key)
        ranked_ids = [tid for _, tid in indexed]

    top_id = ranked_ids[0]
    top_info = tools[top_id]
    top_good, top_bad = stats.get(top_id, (0, 0))
    top_rating_count = (top_good + top_bad) if (top_good + top_bad) > 0 else total_ratings_in_combo

    alternatives = [
        {
            "id": alt_id,
            "name": tools[alt_id]["name"],
            "vendor": tools[alt_id]["vendor"],
            "reason": tools[alt_id]["best_for"],
        }
        for alt_id in ranked_ids[1:3]
    ]

    return {
        "id": top_id,
        "name": top_info["name"],
        "vendor": top_info["vendor"],
        "reason": top_info["best_for"],
        "source": source,
        "rating_count": top_rating_count if source == "learned" else 0,
        "alternatives": alternatives,
        "last_verified": last_verified,
        "tailored_prompt": build_tailored_prompt(
            raw_prompt=prompt,
            tool_name=top_info["name"],
            subject=subject,
            domain=domain,
        ),
    }
