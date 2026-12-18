"""Step 4: 5-feature composite complexity estimator C = w1*L + w2*R + w3*K + w4*S + w5*D."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from backend.core.preprocessor import count_tokens

# Initial heuristic weights specified in Section 7: (L, R, K, S, D)
WEIGHTS_LRKSD: tuple[float, float, float, float, float] = (0.20, 0.25, 0.20, 0.20, 0.15)

_DEEP_REASONING_VERBS = re.compile(
    r"(?i)\b("
    r"design|architect|optimize|prove|derive|analyze|analyse|debug|"
    r"synthesize|evaluate|compare|benchmark|formalize|refactor|"
    r"reconcile|scale|simulate|orchestrate|deconstruct|verify|"
    r"step[- ]by[- ]step"
    r")\b"
)

_CODE_MATH_MARKERS = re.compile(
    r"(```|=>|->|::|\bdef\s+\w+|\bclass\s+\w+|\basync\s+def\b|\bSELECT\b|"
    r"\bSQL\b|\bJOIN\b|\\sum|\\int|\\frac|O\([^)]+\)|[<>=!]=|[∀∃∑∫√≈≠≤≥])"
)

_CONSTRAINT_MARKERS = re.compile(
    r"(?i)(\b(?:must|ensure|constraint|trade-?off|latency|throughput|"
    r"fault[- ]tolerant|json\s+schema|yaml|edge\s+cases?|sla|p99|"
    r"correctness|memory\s+overhead|under\s+network\s+partitions?)\b|"
    r"^\s*(?:\d+\.|[-*])\s+)",
    re.MULTILINE,
)

_DOMAIN_SPECIALIZATION_MARKERS = re.compile(
    r"(?i)\b("
    r"distributed|consistent\s+hashing|redis|raft|paxos|crdt|cap\s+theorem|"
    r"network\s+partitions?|consensus|sharding|microservices|kubernetes|"
    r"cryptography|zero[- ]knowledge|backpropagation|transformer|cuda|"
    r"mvcc|acid|byzantine|idempotency|rate[- ]limiting|token[- ]bucket|"
    r"sql|index\s+usage|joins?|concurrency|deadlock|circuit\s+breaker"
    r")\b"
)

# Short prompts whose underlying deliverable requires heavy multi-step / specialized work
_HEAVY_DELIVERABLE_MARKERS = re.compile(
    r"(?i)(?:\b(?:"
    r"full[- ]?stack|full\s+ppt|pitch\s+deck|slide\s+deck|powerpoint|"
    r"financial\s+model|dcf|valuation\s+model|power\s+bi\s+dashboard|"
    r"e-?commerce\s+(?:app|site|website|platform)|saas\s+(?:app|platform)|mobile\s+app|"
    r"complete\s+(?:app|backend|system|contract|report|workbook)|"
    r"entire\s+(?:app|codebase|platform)|compiler|operating\s+system|"
    r"architecture\s+diagram|flowchart|erd|entity\s+relationship|"
    r"zapier|n8n|automation\s+workflow|train\s+(?:a|an)\s+(?:ml|ai)?\s*model|"
    r"3d\s+video|photorealistic\s+image"
    r")\b|\.(?:xlsx|pptx|docx)\b)"
)


@dataclass(frozen=True)
class ComplexityResult:
    """Composite complexity score and 5-feature vector (L, R, K, S, D)."""

    score: float
    L: float  # Token length normalized
    R: float  # Reasoning depth
    K: float  # Code / math presence
    S: float  # Sub-tasks / constraints
    D: float  # Domain specialization

    # Backward-compatible aliases
    @property
    def length_signal(self) -> float:
        return self.L

    @property
    def reasoning_signal(self) -> float:
        return self.R

    @property
    def syntax_signal(self) -> float:
        return self.K

    @property
    def constraint_signal(self) -> float:
        return self.S

    @property
    def domain_signal(self) -> float:
        return self.D

    def as_vector_dict(self) -> dict[str, float]:
        return {
            "L": self.L,
            "R": self.R,
            "K": self.K,
            "S": self.S,
            "D": self.D,
        }


def estimate_complexity(text: str, token_count: int | None = None) -> ComplexityResult:
    """Compute C = 0.20*L + 0.25*R + 0.20*K + 0.20*S + 0.15*D in [0.0, 1.0]."""
    tokens = token_count if token_count is not None else count_tokens(text)

    # L: Normalized token length (saturates smoothly around ~250 tokens)
    feat_l = min(1.0, math.log1p(tokens) / math.log1p(250))

    # R: Reasoning depth from distinct reasoning cues
    reasoning_cues = {m.lower() for m in _DEEP_REASONING_VERBS.findall(text)}
    if len(reasoning_cues) == 0:
        feat_r = 0.0
    elif len(reasoning_cues) == 1:
        feat_r = 0.50
    elif len(reasoning_cues) == 2:
        feat_r = 0.80
    else:
        feat_r = 1.0

    # K: Code or math presence
    syntax_hits = len(_CODE_MATH_MARKERS.findall(text))
    feat_k = min(1.0, syntax_hits / 3.0)

    # S: Sub-tasks or constraints detected
    constraint_hits = len(_CONSTRAINT_MARKERS.findall(text))
    clause_count = max(0, len(re.findall(r"[;?!.,]\s+", text)))
    feat_s = min(1.0, (constraint_hits * 0.30) + (clause_count * 0.12))

    # D: Domain specialization (distinct niche/technical terms)
    domain_hits = {m.lower() for m in _DOMAIN_SPECIALIZATION_MARKERS.findall(text)}
    feat_d = min(1.0, len(domain_hits) / 3.0)

    # Elevate difficulty signals when a short prompt requests a heavy end-to-end deliverable
    heavy_hits = len(_HEAVY_DELIVERABLE_MARKERS.findall(text))
    if heavy_hits > 0:
        feat_r = max(feat_r, 0.80)
        feat_s = max(feat_s, 0.85)
        feat_d = max(feat_d, 0.80)
        feat_l = max(feat_l, 0.50)

    w1, w2, w3, w4, w5 = WEIGHTS_LRKSD
    raw_score = w1 * feat_l + w2 * feat_r + w3 * feat_k + w4 * feat_s + w5 * feat_d
    score = round(max(0.0, min(1.0, raw_score)), 4)

    return ComplexityResult(
        score=score,
        L=round(feat_l, 4),
        R=round(feat_r, 4),
        K=round(feat_k, 4),
        S=round(feat_s, 4),
        D=round(feat_d, 4),
    )
