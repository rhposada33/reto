"""Inspect extracted policy sections and tokenizer-verified chunks."""

import argparse
import statistics
from collections.abc import Sequence
from pathlib import Path

from emporio.adapters.outbound.retrieval.chunking import create_chunks
from emporio.adapters.outbound.retrieval.pdf_loader import extract_policy
from emporio.adapters.outbound.retrieval.tokenizer import E5TokenCounter
from emporio.bootstrap import load_settings


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspecione o documento de políticas.")
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--show-text", action="store_true")
    options = parser.parse_args(arguments)
    settings = load_settings()
    try:
        document = extract_policy(options.pdf or settings.raw_data_path / "politicas_da_loja.pdf")
        tokenizer = E5TokenCounter(settings.embedding_model)
        chunks = create_chunks(
            document,
            tokenizer,
            size=settings.rag_chunk_size_tokens,
            overlap=settings.rag_chunk_overlap_tokens,
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"Policy inspection failed: {error}\n")
    print(f"Source: {document.source_filename}; SHA-256: {document.document_hash}")
    print(f"Pages: {document.page_count}; version: {document.version}; title: {document.title}")
    print(
        f"Tokenizer: {tokenizer.model_id}; revision: {tokenizer.revision}; "
        f"limit: {tokenizer.max_tokens}"
    )
    for section in document.sections:
        print(f"Section {section.section_id}: {section.title}")
    for chunk in chunks:
        print(
            f"{chunk.chunk_id} section={chunk.section_id} "
            f"pages={chunk.page_start}-{chunk.page_end} tokens={chunk.token_count}"
        )
        if options.show_text:
            print(chunk.text)
    counts = [chunk.token_count for chunk in chunks]
    print(
        f"Chunks: {len(chunks)}; min={min(counts)}; max={max(counts)}; "
        f"mean={statistics.mean(counts):.2f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
