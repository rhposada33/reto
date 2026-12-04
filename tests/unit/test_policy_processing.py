"""Deterministic tests for PDF processing and the retrieval application boundary."""

from dataclasses import replace
from pathlib import Path

import pymupdf
import pytest

from emporio.adapters.outbound.retrieval.chunking import create_chunks
from emporio.adapters.outbound.retrieval.pdf_loader import (
    Paragraph,
    PolicyDocument,
    PolicyDocumentError,
    Section,
    extract_policy,
)
from emporio.application.policies import SearchStorePolicies
from emporio.application.ports.retrieval import PolicyIndexUnavailable, PolicyPassage

ROOT = Path(__file__).resolve().parents[2]


class FakeCounter:
    max_tokens = 512

    def count(self, text: str) -> int:
        return len(text.split()) + 2


class FakeRetriever:
    def search(self, query: str, top_k: int) -> tuple[PolicyPassage, ...]:
        if query == "error":
            raise PolicyIndexUnavailable("unavailable")
        return (PolicyPassage(query, "policy.pdf", "08", "Devoluções", 7, 7, 0.1, "abc"),)


def test_search_validation_and_metadata() -> None:
    search = SearchStorePolicies(FakeRetriever())
    result = search.search("  devolução  ", 1)
    assert result[0].text == "devolução"
    assert result[0].section_id == "08" and result[0].page_start == 7
    with pytest.raises(PolicyIndexUnavailable):
        search.search("error")
    for query, limit in ((" ", 1), ("a" * 2001, 1), ("a", 0), ("a", 11), ("a", True)):
        with pytest.raises(ValueError):
            search.search(query, limit)


def test_actual_pdf_provenance_and_content() -> None:
    document = extract_policy(ROOT / "data/raw/politicas_da_loja.pdf")
    assert document.page_count == 10 and document.version == "1.0"
    assert [s.section_id for s in document.sections] == [f"{i:02}" for i in range(1, 12)]
    assert document.sections[1].title == "Horários de atendimento"
    assert document.sections[7].paragraphs[0].page == 7
    content = " ".join(p.text for section in document.sections for p in section.paragraphs)
    assert "sete dias corridos" in content
    assert "verificação jurídica" in content
    assert "Sumário" not in content and "Página 7" not in content
    assert "Empório da Música | Política fictícia" not in content


def test_bad_pdf_inputs(tmp_path: Path) -> None:
    with pytest.raises(PolicyDocumentError):
        extract_policy(tmp_path / "missing.pdf")
    for content in (b"", b"not a pdf"):
        path = tmp_path / "invalid.pdf"
        path.write_bytes(content)
        with pytest.raises(PolicyDocumentError):
            extract_policy(path)
    empty_pdf = tmp_path / "empty.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.save(empty_pdf)
    with pytest.raises(PolicyDocumentError):
        extract_policy(empty_pdf)


def test_extract_section_across_pages(tmp_path: Path) -> None:
    path = tmp_path / "multipage.pdf"
    with pymupdf.open() as pdf:
        first = pdf.new_page()
        first.insert_text((72, 72), "01. First section")
        first.insert_text((72, 100), "First paragraph.")
        second = pdf.new_page()
        second.insert_text((72, 72), "Continued paragraph.")
        pdf.save(path)
    document = extract_policy(path)
    assert len(document.sections) == 1
    assert [p.page for p in document.sections[0].paragraphs] == [1, 2]
    chunk = create_chunks(document, FakeCounter(), size=30, overlap=2)[0]
    assert (chunk.page_start, chunk.page_end) == (1, 2)


def test_chunking_limits_ids_overlap_and_pages() -> None:
    document = PolicyDocument(
        "id",
        "hash",
        "x.pdf",
        None,
        None,
        2,
        (
            Section(
                "01",
                "Título",
                (
                    Paragraph("um dois tres quatro", 1),
                    Paragraph("cinco seis sete oito", 2),
                    Paragraph("nove dez onze doze", 2),
                ),
            ),
        ),
    )
    chunks = create_chunks(document, FakeCounter(), size=14, overlap=5)
    assert len(chunks) > 1 and chunks == create_chunks(document, FakeCounter(), size=14, overlap=5)
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert all(c.token_count <= 14 and c.section_id == "01" for c in chunks)
    assert any(c.page_start == 1 and c.page_end == 2 for c in chunks)
    assert "cinco seis sete oito" in chunks[0].text
    assert "cinco seis sete oito" in chunks[1].text
    changed = replace(document, document_hash="other")
    assert (
        chunks[0].chunk_id != create_chunks(changed, FakeCounter(), size=14, overlap=5)[0].chunk_id
    )
    for size, overlap in ((0, 0), (10, -1), (10, 10), (513, 0)):
        with pytest.raises(ValueError):
            create_chunks(document, FakeCounter(), size=size, overlap=overlap)


def test_long_paragraph_and_empty_content() -> None:
    document = PolicyDocument(
        "id",
        "hash",
        "x.pdf",
        None,
        None,
        1,
        (Section("01", "Title", (Paragraph(" ", 1), Paragraph(" ".join(["word"] * 60), 1))),),
    )
    chunks = create_chunks(document, FakeCounter(), size=15, overlap=2)
    assert len(chunks) > 1 and all(c.token_count <= 15 for c in chunks)
    assert sum(c.text.count("word") for c in chunks) >= 60
    assert len(chunks) > len(create_chunks(document, FakeCounter(), size=15, overlap=0))
