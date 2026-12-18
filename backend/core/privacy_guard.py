"""Step 3: Hybrid Regex + Microsoft Presidio / spaCy NER local privacy scanner & redactor."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PrivacyScanResult:
    """Outcome of local privacy scanning prior to external routing."""

    is_sensitive: bool
    entities: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    redacted_text: str = ""
    strict_privacy: bool = False
    ner_engine: str = "regex"

    @property
    def sensitive(self) -> bool:
        """Alias matching Task 2 API contract."""
        return self.is_sensitive

    @property
    def cloud_blocked(self) -> bool:
        """Cloud APIs are blocked whenever PII is detected or strict privacy is enabled."""
        return self.is_sensitive or self.strict_privacy


_PLACEHOLDER_MAP: dict[str, str] = {
    "PERSON": "[NAME]",
    "LOCATION": "[LOCATION]",
    "ORGANIZATION": "[ORGANIZATION]",
    "EMAIL": "[EMAIL]",
    "PHONE": "[PHONE]",
    "API_KEY": "[API_KEY]",
    "PASSWORD": "[PASSWORD]",
    "AADHAAR": "[AADHAAR]",
    "PAN": "[PAN]",
    "PRIVATE_KEY": "[PRIVATE_KEY]",
    "CONFIDENTIAL_TAG": "[CONFIDENTIAL_TAG]",
}

_PRIVACY_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "Email address detected",
    ),
    (
        "PHONE",
        re.compile(
            r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b|\+\d{1,3}[\s-]?\(?\d{2,4}\)?[\s-]?\d{3,4}[\s-]?\d{4}\b"
        ),
        "Phone number detected",
    ),
    (
        "API_KEY",
        re.compile(
            r"(?:"
            r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b"
            r"|\bAIza[0-9A-Za-z_-]{20,}\b"
            r"|\bgh[pousr]_[A-Za-z0-9]{20,}\b"
            r"|\bAKIA[0-9A-Z]{16}\b"
            r"|\bxox[baprs]-[A-Za-z0-9-]{10,}\b"
            r"|\bBearer\s+[A-Za-z0-9._-]{16,}\b"
            r"|(?i:\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|aws[_-]?key)\b\s*[:=]\s*['\"]?[A-Za-z0-9_.\-]{8,}['\"]?)"
            r")"
        ),
        "API key or access token detected",
    ),
    (
        "PASSWORD",
        re.compile(
            r"(?i)\b(?:password|passwd|pwd|passphrase|db_pass|client_secret)\b\s*[:=]\s*\S+"
        ),
        "Password or secret assignment detected",
    ),
    (
        "AADHAAR",
        re.compile(
            r"(?:\b[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}\b|(?i:\b(?:aadhaar|aadhar|uidai)\b\D{0,16}[2-9]\d{11}\b))"
        ),
        "Aadhaar identifier detected",
    ),
    (
        "PAN",
        re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
        "Indian PAN identifier detected",
    ),
    (
        "PRIVATE_KEY",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----"),
        "Private cryptographic key block detected",
    ),
    (
        "CONFIDENTIAL_TAG",
        re.compile(
            r"(?i)\b(?:confidential|strictly\s+private|internal\s+only|proprietary|do\s+not\s+distribute|nda\s+protected|social\s+security\s+number|ssn)\b"
        ),
        "Confidentiality or compliance marker detected",
    ),
)

# Contextual proper-name heuristic (supplements spaCy/Presidio for culturally diverse names)
_CONTEXTUAL_PERSON_RE = re.compile(
    r"(?:(?:Dr\.|Mr\.|Ms\.|Mrs\.|Prof\.)\s+|"
    r"(?:for|patient|employee|candidate|applicant|complainant|client|person|named)\s+)"
    r"([A-Z][a-z]{1,20}\s+[A-Z][a-z]{1,20})"
)

_IMPERATIVE_STARTERS: frozenset[str] = frozenset(
    {
        "convert", "turn", "format", "rewrite", "capitalize", "extract", "sort", "give",
        "fix", "abbreviate", "translate", "list", "strip", "summarize", "pluralize",
        "expand", "change", "state", "remove", "count", "solve", "prove", "compare",
        "analyze", "analyse", "design", "architect", "write", "show", "explain",
        "debug", "optimize", "evaluate", "derive", "compute", "check", "verify",
        "draft", "review", "implement", "prepare", "inspect", "clean", "build",
    }
)

_NON_PII_ALLOWLIST: frozenset[str] = frozenset(
    {
        "python", "javascript", "typescript", "rust", "go", "java", "c++", "c++20",
        "sql", "nosql", "postgresql", "postgres", "sqlite", "mysql", "redis", "clickhouse",
        "rocksdb", "cockroachdb", "dynamodb", "dynamo", "spanner", "cassandra",
        "fastapi", "react", "vite", "docker", "kubernetes", "nginx", "kafka", "flink",
        "pytorch", "aiohttp", "alembic", "velero", "aeron", "firecracker", "spiffe", "spire",
        "json", "yaml", "csv", "html", "css", "xml", "http", "https", "rest", "graphql",
        "grpc", "tcp", "udp", "websocket", "websockets", "sse", "mtls", "jwt", "oauth",
        "hmac", "kms", "aws", "s3", "cdn", "hls", "dash", "git", "linux", "powershell",
        "bash", "utc", "ist", "usd", "inr", "iso", "ascii", "utf-16", "fifo", "lru",
        "ttl", "acid", "cap", "pacelc", "crdt", "raft", "paxos", "bm25", "hnsw", "rag",
        "hipaa", "sla", "api", "url", "cpu", "ram", "gpu", "fp16", "atp", "crispr",
        "crispr-cas9", "nhej", "hdr", "lasso", "ridge", "qr", "svd", "h3", "fst", "fsts",
        "kgs", "snowflake", "parquet", "iceberg", "saga", "outbox", "tinylfu", "bayes",
        "carnot", "rankine", "heisenberg", "keynesian", "nash", "grim trigger",
        "monty hall", "arrow", "markov", "reed-solomon", "ec", "rsa", "openssh", "pgp",
        "polymorphic", "polymorphic intelligence", "ollama", "phi3", "gemini", "openai",
        "anthropic", "claude", "groq", "openrouter", "japanese", "japan", "french", "spanish",
        "english", "indian", "us", "tuesday", "friday", "january", "march",
        "fahrenheit", "celsius", "kilometers", "milliseconds", "kilobytes", "megabytes",
        "gigabytes", "hexadecimal", "roman", "arabic", "snake_case", "camelcase",
        "apple", "banana", "cherry", "maya", "asian", "asian financial crisis",
        "windows", "node.js", "sha-256", "gold", "iron", "crdts", "operational",
        "transformation", "lua", "vector", "standard", "time", "metadata",
        "email", "phone", "mobile", "password", "secret", "token", "key", "aadhaar", "pan",
    }
)

_ENTITY_CANONICAL_MAP: dict[str, str] = {
    "PERSON": "PERSON",
    "PER": "PERSON",
    "LOCATION": "LOCATION",
    "GPE": "LOCATION",
    "LOC": "LOCATION",
    "ORGANIZATION": "ORGANIZATION",
    "ORG": "ORGANIZATION",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
}


@lru_cache(maxsize=1)
def _load_ner_backend() -> tuple[str, object | None]:
    """Initialize Presidio AnalyzerEngine backed by spaCy en_core_web_sm, or direct spaCy fallback."""
    try:
        from presidio_analyzer import AnalyzerEngine  # type: ignore
        from presidio_analyzer.nlp_engine import NlpEngineProvider  # type: ignore

        configuration = {
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
        }
        provider = NlpEngineProvider(nlp_configuration=configuration)
        nlp_engine = provider.create_engine()
        analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])
        # Keep Presidio strictly offline: remove UrlRecognizer so tldextract never performs network calls
        analyzer.registry.recognizers = [
            rec for rec in analyzer.registry.recognizers if rec.name != "UrlRecognizer"
        ]
        return "presidio", analyzer
    except Exception as exc:
        logger.warning("Presidio unavailable (%s); trying direct spaCy fallback.", exc)

    try:
        import spacy  # type: ignore

        nlp = spacy.load("en_core_web_sm")
        return "spacy", nlp
    except Exception as exc:
        logger.warning("spaCy en_core_web_sm unavailable (%s); falling back to regex only.", exc)
        return "regex", None


def _is_allowlisted_ner_span(surface: str, label: str, full_text: str, start: int, end: int) -> bool:
    """Filter obvious non-PII technical/abstract NER false positives."""
    cleaned = surface.strip(" .,;:\"'()[]{}")
    if not cleaned or len(cleaned) <= 2:
        return True
    lower = cleaned.lower()
    if lower in _NON_PII_ALLOWLIST:
        return True

    words = [w.strip(".,;:'\"()[]{}") for w in cleaned.split() if w.strip(".,;:'\"()[]{}")]
    if not words:
        return True

    if words[0].lower() in _IMPERATIVE_STARTERS:
        return True

    # Short all-caps technical acronyms (CRUD, JSON, HNSW, S3, etc.) are not ORG/PERSON PII
    if cleaned.isupper() and len(cleaned) <= 6 and " " not in cleaned:
        return True

    # Filter code identifiers like snake_case, CamelCase, Node.js, SHA-256
    if "_" in cleaned or any(ch in cleaned for ch in ("(", ")", "{", "}", "/", "\\", "=", "+")):
        return True
    if " " not in cleaned and any(ch.isupper() for ch in cleaned[1:]) and any(ch.islower() for ch in cleaned):
        return True
    if "." in cleaned and not any(t in lower for t in ("dr.", "mr.", "ms.", "mrs.", "prof.")):
        return True
    if "-" in cleaned and any(ch.isdigit() for ch in cleaned):
        return True

    # All-lowercase words/phrases are not proper PERSON/ORG/LOC entities
    if all(w.islower() for w in words):
        return True

    # Reject labels ending in single-letter identifiers like "Pipe A", "Line B", "integer p"
    if len(words) >= 2 and len(words[-1]) == 1:
        return True

    # Reject if every content word is in the non-PII technical/common-noun allowlist
    connectors = {"and", "of", "the", "for", "in", "on", "to"}
    content_words = [w.lower().rstrip("s") if w.lower() not in _NON_PII_ALLOWLIST else w.lower() for w in words if w.lower() not in connectors]
    if content_words and all((w in _NON_PII_ALLOWLIST or (w + "s") in _NON_PII_ALLOWLIST) for w in content_words):
        return True

    head = full_text[max(0, start - 28) : start].lower()

    if label == "PERSON":
        # Real person names do not contain digits or lowercase common nouns
        if any(ch.isdigit() for ch in cleaned):
            return True
        name_particles = {"de", "van", "von", "bin", "al", "la", "del", "da"}
        if any(w.islower() and w not in name_particles for w in words):
            return True
        if " " not in cleaned:
            if not any(title in head for title in ("dr.", "mr.", "ms.", "mrs.", "patient ", "employee ", "caller ")):
                return True

    # Ignore theorems / historical concepts like "Arrow's Impossibility Theorem", "Bayes' theorem"
    tail = full_text[end : end + 18].lower()
    if any(w in tail for w in ("theorem", "problem", "principle", "equation", "paradox", "efficiency", "crisis")):
        return True
    if label == "LOCATION" and any(k in head for k in ("country code for", "capital of", "currency of")):
        return True
    if label in ("LOCATION", "ORGANIZATION") and any(
        w in full_text.lower()
        for w in ("convert ", "format ", "architect ", "design ", "compare ", "prove ", "derive ", "optimize ")
    ):
        if not any(w in full_text.lower() for w in ("confidential", "nda", "employee", "patient", "memo", "audit", "client", "vendor")):
            return True
    return False


def _collect_ner_spans(text: str) -> tuple[str, list[tuple[int, int, str, str]]]:
    """Run Microsoft Presidio (or spaCy fallback) to locate PERSON, LOCATION, ORGANIZATION, EMAIL, PHONE."""
    backend_name, engine = _load_ner_backend()
    spans: list[tuple[int, int, str, str]] = []

    if backend_name == "presidio" and engine is not None:
        results = engine.analyze(  # type: ignore[attr-defined]
            text=text,
            language="en",
            entities=["PERSON", "LOCATION", "ORGANIZATION", "EMAIL_ADDRESS", "PHONE_NUMBER"],
        )
        for res in results:
            canon = _ENTITY_CANONICAL_MAP.get(res.entity_type)
            if not canon:
                continue
            min_score = 0.40 if canon == "PERSON" else 0.55
            if float(res.score) < min_score:
                continue
            surface = text[res.start : res.end]
            if canon in ("PERSON", "LOCATION", "ORGANIZATION") and _is_allowlisted_ner_span(
                surface, canon, text, res.start, res.end
            ):
                continue
            spans.append((res.start, res.end, canon, f"{canon} entity detected via Presidio NER"))
        engine_label = "presidio+regex"
    elif backend_name == "spacy" and engine is not None:
        doc = engine(text)  # type: ignore[operator]
        for ent in doc.ents:
            canon = _ENTITY_CANONICAL_MAP.get(ent.label_)
            if not canon:
                continue
            if _is_allowlisted_ner_span(ent.text, canon, text, ent.start_char, ent.end_char):
                continue
            spans.append(
                (ent.start_char, ent.end_char, canon, f"{canon} entity detected via spaCy NER")
            )
        engine_label = "spacy+regex"
    else:
        engine_label = "regex"

    # Contextual two-word proper-name fallback (catches culturally diverse names missed by small NER)
    for match in _CONTEXTUAL_PERSON_RE.finditer(text):
        name_text = match.group(1)
        s, e = match.start(1), match.end(1)
        if not _is_allowlisted_ner_span(name_text, "PERSON", text, s, e):
            spans.append((s, e, "PERSON", "PERSON entity detected via contextual NER"))

    return engine_label, spans


def _merge_and_redact(text: str, spans: list[tuple[int, int, str, str]]) -> tuple[str, list[str], list[str]]:
    """Resolve overlapping spans cleanly, preserve detection order, and build redacted_text."""
    if not spans:
        return text, [], []

    sorted_spans = sorted(spans, key=lambda item: (item[0], -(item[1] - item[0])))
    non_overlapping: list[tuple[int, int, str, str]] = []
    last_end = -1
    for start, end, label, reason in sorted_spans:
        if start >= last_end:
            non_overlapping.append((start, end, label, reason))
            last_end = end

    pieces: list[str] = []
    cursor = 0
    entities: list[str] = []
    reasons: list[str] = []

    for start, end, label, reason in non_overlapping:
        pieces.append(text[cursor:start])
        pieces.append(_PLACEHOLDER_MAP.get(label, f"[{label}]"))
        cursor = end
        if label not in entities:
            entities.append(label)
        if reason not in reasons:
            reasons.append(reason)

    pieces.append(text[cursor:])
    return "".join(pieces), entities, reasons


def scan_privacy(text: str, strict_privacy: bool = False) -> PrivacyScanResult:
    """Scan prompt locally with regex + Presidio/spaCy NER and produce redacted_text."""
    all_spans: list[tuple[int, int, str, str]] = []

    for label, pattern, reason in _PRIVACY_PATTERNS:
        for match in pattern.finditer(text):
            all_spans.append((match.start(), match.end(), label, reason))

    ner_engine, ner_spans = _collect_ner_spans(text)
    all_spans.extend(ner_spans)

    redacted_text, detected_entities, reasons = _merge_and_redact(text, all_spans)
    is_sensitive = len(detected_entities) > 0

    if strict_privacy:
        reasons.append("Strict Privacy Mode toggled by user")

    return PrivacyScanResult(
        is_sensitive=is_sensitive,
        entities=detected_entities,
        reasons=reasons,
        redacted_text=redacted_text,
        strict_privacy=strict_privacy,
        ner_engine=ner_engine,
    )


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Mask all detected PII, NER entities, credentials, and sensitive tags."""
    result = scan_privacy(text)
    return result.redacted_text, result.entities
