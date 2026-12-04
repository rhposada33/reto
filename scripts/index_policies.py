"""Explicitly build or reuse a validated local policy index."""

import argparse
import time
from collections.abc import Sequence
from pathlib import Path

from emporio.bootstrap import build_policy_indexer, load_settings


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Indexar políticas sintéticas em ChromaDB.")
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--vector-store", type=Path)
    parser.add_argument("--collection")
    parser.add_argument("--rebuild", action="store_true")
    options = parser.parse_args(arguments)
    settings = load_settings()
    overrides = {}
    if options.vector_store:
        overrides["vector_store_path"] = options.vector_store.resolve()
    if options.collection:
        overrides["vector_collection_name"] = options.collection
    if overrides:
        settings = type(settings)(**{**settings.model_dump(), **overrides})
    start = time.perf_counter()
    try:
        indexer = build_policy_indexer(settings)
        status, manifest = indexer.build(
            options.pdf or settings.raw_data_path / "politicas_da_loja.pdf", rebuild=options.rebuild
        )
    except Exception as error:
        print(f"Indexing failed: {type(error).__name__}: {error}")
        return 1
    print(f"status={status} validation=ok source_sha256={manifest.document_hash}")
    print(f"records={manifest.chunk_count} dimension={manifest.dimension} metric={manifest.metric}")
    print(f"model={manifest.model_id} revision={manifest.resolved_revision}")
    print(f"collection={manifest.logical_collection} generation={manifest.generation}")
    print(f"manifest={indexer.manifest_path} duration={time.perf_counter() - start:.3f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
