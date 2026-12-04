"""Real local ChromaDB with deterministic fake embeddings."""

import math
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import chromadb
import pytest
from chromadb.config import Settings

from emporio.adapters.outbound.retrieval.indexing import (
    IndexErrorState,
    PolicyIndexer,
    _validate_chunks,
    check_compatibility,
    load_manifest,
)
from emporio.adapters.outbound.retrieval.pdf_loader import extract_policy
from emporio.adapters.outbound.retrieval.vector_store import ChromaPolicyStore, validate_vectors

SOURCE = Path(__file__).resolve().parents[2] / "data/raw/politicas_da_loja.pdf"


class Counter:
    max_tokens = 512

    def count(self, text: str) -> int:
        return len(text.split()) + 2


class Embedder:
    model_id = "fake"
    dimension = 3
    requested_revision = "revision"
    resolved_revision = "revision"

    def embed_passages(self, passages: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0] if i % 2 else [0.0, 1.0, 0.0] for i, _ in enumerate(passages)]


def indexer(path: Path, factory=None, **changes) -> PolicyIndexer:
    return PolicyIndexer(
        path,
        "store_policies",
        Counter(),
        factory or Embedder,
        model_id=changes.get("model_id", "fake"),
        revision=changes.get("revision", "revision"),
        dimension=changes.get("dimension", 3),
        size=changes.get("size", 300),
        overlap=50,
    )


def test_index_lifecycle_and_vector_query(tmp_path: Path) -> None:
    calls = Mock(side_effect=Embedder)
    index = indexer(tmp_path, calls)
    status, manifest = index.build(SOURCE)
    assert status == "built" and manifest.chunk_count == 11
    chunks, expected = index.prepare(SOURCE)
    store = ChromaPolicyStore(tmp_path)
    store.verify(manifest.generation, chunks, 3)
    result = store.query(manifest.generation, [1, 0, 0], 3, 5)
    assert len(result) == 5 and result[0].distance == pytest.approx(0.0, abs=1e-6)
    assert all(x.page_start > 0 and x.section_id for x in result)
    assert index.build(SOURCE) == ("reused", manifest)
    assert calls.call_count == 1
    assert load_manifest(index.manifest_path) == manifest
    check_compatibility(manifest, expected)
    for changed in (
        replace(expected, document_hash="changed"),
        replace(expected, model_id="other"),
        replace(expected, requested_revision="other"),
        replace(expected, dimension=4),
        replace(expected, chunk_size=301),
        replace(expected, input_version="other"),
        replace(expected, metric="l2"),
    ):
        with pytest.raises(IndexErrorState):
            check_compatibility(manifest, changed)
    status, replacement = index.build(SOURCE, rebuild=True)
    assert status == "built" and replacement.generation != manifest.generation
    store.verify(manifest.generation, chunks, 3)
    store.verify(replacement.generation, chunks, 3)


def test_failed_rebuild_preserves_active_and_unrelated(tmp_path: Path, monkeypatch) -> None:
    index = indexer(tmp_path)
    _, original = index.build(SOURCE)
    client = chromadb.PersistentClient(
        path=str(tmp_path), settings=Settings(anonymized_telemetry=False)
    )
    client.create_collection("unrelated", embedding_function=None)
    broken = indexer(tmp_path, Mock(side_effect=RuntimeError("model failed")))
    with pytest.raises(RuntimeError):
        broken.build(SOURCE, rebuild=True)
    assert load_manifest(index.manifest_path) == original

    def fail_publish(*args):
        raise OSError("publication failed")

    monkeypatch.setattr("emporio.adapters.outbound.retrieval.indexing.os.replace", fail_publish)
    with pytest.raises(OSError):
        index.build(SOURCE, rebuild=True)
    assert load_manifest(index.manifest_path) == original
    chunks, _ = index.prepare(SOURCE)
    ChromaPolicyStore(tmp_path).verify(original.generation, chunks, 3)
    assert client.get_collection("unrelated", embedding_function=None).count() == 0


def test_invalid_vectors() -> None:
    for vectors, dimension, count in (
        ([], 3, 1),
        ([[1, 0]], 3, 1),
        ([[math.nan, 0, 0]], 3, 1),
        ([[0, 0, 0]], 3, 1),
    ):
        with pytest.raises(ValueError):
            validate_vectors(vectors, dimension, count)


def test_missing_index_and_invalid_provenance(tmp_path: Path) -> None:
    index = indexer(tmp_path)
    assert load_manifest(index.manifest_path) is None
    with pytest.raises(IndexErrorState, match="missing"):
        index.open_validated(SOURCE)
    chunks, _ = index.prepare(SOURCE)
    document = extract_policy(SOURCE)
    for bad in (
        replace(chunks[0], page_start=0),
        replace(chunks[0], section_title=""),
        replace(chunks[0], page_end=100),
        replace(chunks[0], text=""),
    ):
        with pytest.raises(ValueError):
            _validate_chunks((bad, *chunks[1:]), document)
    with pytest.raises(ValueError):
        _validate_chunks((chunks[0], chunks[0]), document)


def test_corrupted_generation_is_rejected(tmp_path: Path) -> None:
    index = indexer(tmp_path)
    _, manifest = index.build(SOURCE)
    client = chromadb.PersistentClient(
        path=str(tmp_path), settings=Settings(anonymized_telemetry=False)
    )
    client.delete_collection(manifest.generation)
    with pytest.raises(IndexErrorState):
        index.open_validated(SOURCE)
