"""Step 2: Prompt normalization, token counting, and context buffer enforcement."""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from dataclasses import dataclass

from backend.core.config import settings


class PromptBufferExceededError(ValueError):
    """Raised when a prompt exceeds the hard OS context buffer limit."""


@dataclass(frozen=True)
class PreprocessedPrompt:
    """Normalized prompt metadata produced by Step 2."""

    original_text: str
    normalized_text: str
    token_count: int
    prompt_sha256: str
    was_chunked: bool = False
    chunks: tuple[str, ...] = ()


def count_tokens(text: str) -> int:
    """Count tokens using tiktoken if installed, otherwise deterministic 1.3x word heuristic."""
    stripped = text.strip()
    if not stripped:
        return 0
    try:
        import tiktoken  # type: ignore

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(stripped))
    except Exception:
        return max(1, math.ceil(len(stripped.split()) * 1.3))


def normalize_text(text: str) -> str:
    """Normalize Unicode, strip control bytes, and collapse excessive horizontal whitespace."""
    normalized = unicodedata.normalize("NFKC", text)
    # Remove null bytes and non-printable control chars except newline and tab
    normalized = "".join(
        ch for ch in normalized if ch in ("\n", "\t") or (ord(ch) >= 32 and ord(ch) != 127)
    )
    # Collapse runs of spaces/tabs per line without destroying newlines or indentation structure
    lines = [re.sub(r"[ \t]{2,}", " ", line.rstrip()) for line in normalized.splitlines()]
    # Collapse >2 consecutive blank lines
    collapsed = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return collapsed


def chunk_prompt(text: str, chunk_token_limit: int) -> list[str]:
    """Split oversized text into token-bounded chunks preserving word boundaries."""
    words = text.split()
    if not words:
        return []
    max_words = max(1, int(chunk_token_limit / 1.3))
    return [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]


def preprocess_prompt(
    text: str,
    max_tokens: int | None = None,
    allow_chunking: bool = False,
) -> PreprocessedPrompt:
    """Normalize text, count tokens, compute SHA-256 digest, and enforce context limits."""
    limit = max_tokens if max_tokens is not None else settings.MAX_PROMPT_TOKENS
    normalized = normalize_text(text)
    if not normalized:
        raise ValueError("Prompt cannot be empty after normalization.")

    tokens = count_tokens(normalized)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    if tokens > limit:
        if allow_chunking:
            chunks = tuple(chunk_prompt(normalized, limit))
            return PreprocessedPrompt(
                original_text=text,
                normalized_text=chunks[0],
                token_count=count_tokens(chunks[0]),
                prompt_sha256=digest,
                was_chunked=True,
                chunks=chunks,
            )
        raise PromptBufferExceededError(
            f"Prompt token count ({tokens}) exceeds context buffer limit ({limit})."
        )

    return PreprocessedPrompt(
        original_text=text,
        normalized_text=normalized,
        token_count=tokens,
        prompt_sha256=digest,
        was_chunked=False,
        chunks=(normalized,),
    )
