"""Deterministic section and paragraph aware chunking with injectable token counts."""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Protocol

from emporio.adapters.outbound.retrieval.inputs import prepare_e5
from emporio.adapters.outbound.retrieval.pdf_loader import PolicyDocument, Section

STRATEGY_VERSION = "section-paragraph-v1"


class TokenCounter(Protocol):
    """Count full model inputs including special tokens."""

    max_tokens: int

    def count(self, text: str) -> int: ...


@dataclass(frozen=True, slots=True)
class PolicyChunk:
    chunk_id: str
    document_id: str
    document_hash: str
    source_filename: str
    document_version: str | None
    section_id: str
    section_title: str
    page_start: int
    page_end: int
    chunk_index: int
    token_count: int
    text: str


def create_chunks(
    document: PolicyDocument, tokenizer: TokenCounter, *, size: int = 300, overlap: int = 50
) -> tuple[PolicyChunk, ...]:
    """Split only within sections and count the complete E5 passage input."""
    if size < 1 or overlap < 0 or overlap >= size or size > tokenizer.max_tokens:
        raise ValueError("Invalid chunk size, overlap, or tokenizer maximum")
    result: list[PolicyChunk] = []
    for section in document.sections:
        result.extend(_chunk_section(document, section, tokenizer, size, overlap))
    return tuple(result)


def _chunk_section(
    document: PolicyDocument, section: Section, tokenizer: TokenCounter, size: int, overlap: int
) -> list[PolicyChunk]:
    heading = f"{section.section_id}. {section.title}"

    def input_text(parts: list[tuple[str, int]]) -> str:
        content = heading + "\n" + "\n\n".join(text for text, _ in parts)
        return prepare_e5(content, "passage")

    if tokenizer.count(input_text([])) >= size:
        raise ValueError("Section heading leaves no room for content")
    chunks: list[PolicyChunk] = []
    parts: list[tuple[str, int]] = []

    def emit() -> None:
        nonlocal parts
        if not parts:
            return
        text = heading + "\n" + "\n\n".join(value for value, _ in parts)
        count = tokenizer.count(prepare_e5(text, "passage"))
        index = len(chunks)
        identity = json.dumps(
            [
                document.document_hash,
                section.section_id,
                index,
                STRATEGY_VERSION,
                size,
                overlap,
                text,
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        chunks.append(
            PolicyChunk(
                hashlib.sha256(identity.encode("utf-8")).hexdigest(),
                document.document_id,
                document.document_hash,
                document.source_filename,
                document.version,
                section.section_id,
                section.title,
                min(p for _, p in parts),
                max(p for _, p in parts),
                index,
                count,
                text,
            )
        )
        retained: list[tuple[str, int]] = []
        for part in reversed(parts):
            candidate = [part, *retained]
            if tokenizer.count(input_text(candidate)) - tokenizer.count(input_text([])) > overlap:
                break
            retained = candidate
        parts = retained

    for paragraph in section.paragraphs:
        if not paragraph.text.strip():
            continue
        words = re.findall(r"\S+", paragraph.text)
        remaining = words
        while remaining:
            candidate = " ".join(remaining)
            if tokenizer.count(input_text([*parts, (candidate, paragraph.page)])) <= size:
                parts.append((candidate, paragraph.page))
                break
            if parts:
                if tokenizer.count(input_text([(candidate, paragraph.page)])) > size:
                    length = 0
                    for i in range(1, len(remaining) + 1):
                        partial = (" ".join(remaining[:i]), paragraph.page)
                        if tokenizer.count(input_text([*parts, partial])) > size:
                            break
                        length = i
                    if length:
                        parts.append((" ".join(remaining[:length]), paragraph.page))
                        remaining = remaining[length:]
                previous = parts
                emit()
                if parts == previous:
                    parts = []
                continue
            length = 0
            for i in range(1, len(remaining) + 1):
                if tokenizer.count(input_text([(" ".join(remaining[:i]), paragraph.page)])) > size:
                    break
                length = i
            if length == 0:
                raise ValueError("A single word exceeds the configured token limit")
            parts.append((" ".join(remaining[:length]), paragraph.page))
            consumed = remaining[:length]
            remaining = remaining[length:]
            emit()
            if remaining:
                parts = []
                retained: list[str] = []
                baseline = tokenizer.count(input_text([]))
                for word in reversed(consumed):
                    candidate_words = [word, *retained]
                    retained_part = (" ".join(candidate_words), paragraph.page)
                    following_word = (remaining[0], paragraph.page)
                    if (
                        tokenizer.count(input_text([retained_part])) - baseline > overlap
                        or tokenizer.count(input_text([retained_part, following_word])) > size
                    ):
                        break
                    retained = candidate_words
                if retained:
                    parts = [(" ".join(retained), paragraph.page)]
    if parts:
        emit()
    return chunks
