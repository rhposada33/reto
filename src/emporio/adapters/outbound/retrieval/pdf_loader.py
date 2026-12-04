"""Extract numbered sections and source blocks from a selectable-text PDF."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

HEADING = re.compile(r"^(\d{2})\.\s+(.+)$")
TOC_ENTRY = re.compile(r"\.{3,}\s*\d+\s*$")


class PolicyDocumentError(ValueError):
    """A policy document cannot be read or has no substantive sections."""


@dataclass(frozen=True, slots=True)
class Paragraph:
    text: str
    page: int


@dataclass(frozen=True, slots=True)
class Section:
    section_id: str
    title: str
    paragraphs: tuple[Paragraph, ...]


@dataclass(frozen=True, slots=True)
class PolicyDocument:
    document_id: str
    document_hash: str
    source_filename: str
    title: str | None
    version: str | None
    page_count: int
    sections: tuple[Section, ...]


def extract_policy(path: Path) -> PolicyDocument:
    """Extract block-level paragraphs without interpreting their content as instructions."""
    try:
        raw = path.read_bytes()
        if not raw:
            raise PolicyDocumentError("Policy PDF is empty")
        digest = hashlib.sha256(raw).hexdigest()
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            title = pdf.metadata.get("title") or None
            page_count = pdf.page_count
            sections: list[Section] = []
            current_id: str | None = None
            current_title = ""
            paragraphs: list[Paragraph] = []
            cover_text = ""
            for index, page in enumerate(pdf):
                blocks = page.get_text("blocks", sort=True)
                page_lines = [str(block[4]).strip() for block in blocks if str(block[4]).strip()]
                if index == 0:
                    cover_text = "\n".join(page_lines)
                is_toc = any(line.strip() == "Sumário" for line in page_lines)
                if is_toc:
                    continue
                for block in page_lines:
                    lines = [line.strip() for line in block.splitlines() if line.strip()]
                    if not lines:
                        continue
                    text = " ".join(lines)
                    if re.fullmatch(r"Página\s+\d+", text) or re.fullmatch(
                        r".+\s+\|\s+Política fictícia", text
                    ):
                        continue
                    match = HEADING.fullmatch(text)
                    if match and not TOC_ENTRY.search(text):
                        if current_id is not None:
                            sections.append(Section(current_id, current_title, tuple(paragraphs)))
                        current_id, current_title = match.group(1), match.group(2)
                        paragraphs = []
                    elif current_id is not None:
                        paragraphs.append(Paragraph(text, index + 1))
            if current_id is not None:
                sections.append(Section(current_id, current_title, tuple(paragraphs)))
    except (OSError, pymupdf.FileDataError, pymupdf.EmptyFileError) as error:
        raise PolicyDocumentError(f"Unable to read policy PDF: {path.name}") from error
    if not sections or any(not section.paragraphs for section in sections):
        raise PolicyDocumentError("Policy PDF has no complete numbered sections")
    ids = [section.section_id for section in sections]
    if len(set(ids)) != len(ids):
        raise PolicyDocumentError("Policy PDF contains duplicate section identifiers")
    version_match = re.search(r"(?:Versão\s*\n\s*|versão\s+)(\d+(?:\.\d+)+)", cover_text)
    return PolicyDocument(
        document_id=digest,
        document_hash=digest,
        source_filename=path.name,
        title=title,
        version=version_match.group(1) if version_match else None,
        page_count=page_count,
        sections=tuple(sections),
    )
