"""Build, verify and publish isolated policy index generations."""

import hashlib
import json
import os
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from emporio.adapters.outbound.retrieval.chunking import (
    STRATEGY_VERSION,
    PolicyChunk,
    TokenCounter,
    create_chunks,
)
from emporio.adapters.outbound.retrieval.pdf_loader import PolicyDocument, extract_policy
from emporio.adapters.outbound.retrieval.vector_store import (
    ChromaPolicyStore,
    IndexErrorState,
    metadata_for,
    validate_vectors,
)
from emporio.application.ports.retrieval import PassageEmbedder

SCHEMA_VERSION = 1
INPUT_VERSION = "e5-prefix-v1"


@dataclass(frozen=True, slots=True)
class IndexManifest:
    schema_version: int
    document_id: str
    source_filename: str
    document_hash: str
    document_version: str | None
    model_id: str
    requested_revision: str
    resolved_revision: str | None
    dimension: int
    normalization: str
    input_version: str
    chunking_version: str
    chunk_size: int
    chunk_overlap: int
    metric: str
    logical_collection: str
    generation: str
    chunk_count: int
    records_digest: str


def _digest(chunks: tuple[PolicyChunk, ...]) -> str:
    payload = [(c.chunk_id, c.text, metadata_for(c)) for c in chunks]
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()


def expected_manifest(
    document: PolicyDocument,
    chunks: tuple[PolicyChunk, ...],
    *,
    model_id: str,
    revision: str,
    dimension: int,
    size: int,
    overlap: int,
    collection: str,
) -> IndexManifest:
    return IndexManifest(
        SCHEMA_VERSION,
        document.document_id,
        document.source_filename,
        document.document_hash,
        document.version,
        model_id,
        revision,
        revision,
        dimension,
        "l2",
        INPUT_VERSION,
        STRATEGY_VERSION,
        size,
        overlap,
        "cosine",
        collection,
        "",
        len(chunks),
        _digest(chunks),
    )


def load_manifest(path: Path) -> IndexManifest | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        manifest = IndexManifest(**data)
        if not manifest.generation or not manifest.resolved_revision:
            raise ValueError("Missing generation or resolved revision")
        return manifest
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise IndexErrorState("Published policy manifest is invalid") from error


def check_compatibility(actual: IndexManifest, expected: IndexManifest) -> None:
    if actual.document_hash != expected.document_hash:
        raise IndexErrorState("Policy index is stale; explicit rebuild required")
    if replace(actual, generation="") != expected:
        raise IndexErrorState("Policy index is incompatible; explicit rebuild required")


def _validate_chunks(chunks: tuple[PolicyChunk, ...], document: PolicyDocument) -> None:
    if not chunks or len({c.chunk_id for c in chunks}) != len(chunks):
        raise ValueError("Policy chunks are empty or have duplicate identifiers")
    for chunk in chunks:
        if (
            not chunk.text.strip()
            or not chunk.section_id
            or not chunk.section_title
            or not chunk.source_filename
            or not chunk.document_hash
            or not chunk.document_id
            or chunk.page_start < 1
            or chunk.page_end < chunk.page_start
            or chunk.page_end > document.page_count
            or chunk.token_count < 1
            or chunk.document_hash != document.document_hash
            or chunk.document_id != document.document_id
            or chunk.source_filename != document.source_filename
        ):
            raise ValueError("Policy chunk has invalid provenance")


class PolicyIndexer:
    def __init__(
        self,
        path: Path,
        collection: str,
        tokenizer: TokenCounter,
        embedder_factory: Callable[[], PassageEmbedder],
        *,
        model_id: str,
        revision: str,
        dimension: int,
        size: int = 300,
        overlap: int = 50,
    ) -> None:
        self.path, self.collection, self.tokenizer = path, collection, tokenizer
        self.embedder_factory, self.model_id, self.revision = embedder_factory, model_id, revision
        self.dimension, self.size, self.overlap = dimension, size, overlap
        self.manifest_path = path / f"{collection}.manifest.json"

    def prepare(self, source: Path) -> tuple[tuple[PolicyChunk, ...], IndexManifest]:
        document = extract_policy(source)
        chunks = create_chunks(document, self.tokenizer, size=self.size, overlap=self.overlap)
        _validate_chunks(chunks, document)
        return chunks, expected_manifest(
            document,
            chunks,
            model_id=self.model_id,
            revision=self.revision,
            dimension=self.dimension,
            size=self.size,
            overlap=self.overlap,
            collection=self.collection,
        )

    def open_validated(self, source: Path) -> tuple[ChromaPolicyStore, IndexManifest]:
        """Open only the published generation compatible with the current source/configuration."""
        chunks, expected = self.prepare(source)
        manifest = load_manifest(self.manifest_path)
        if manifest is None:
            raise IndexErrorState("Policy index is missing; run the indexing command")
        check_compatibility(manifest, expected)
        store = ChromaPolicyStore(self.path)
        store.verify(manifest.generation, chunks, self.dimension)
        return store, manifest

    def build(self, source: Path, *, rebuild: bool = False) -> tuple[str, IndexManifest]:
        chunks, expected = self.prepare(source)
        self.path.mkdir(parents=True, exist_ok=True)
        lock_path = self.path / f"{self.collection}.lock"
        try:
            lock = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as error:
            raise IndexErrorState("Another indexing operation holds the policy lock") from error
        os.close(lock)
        try:
            store = ChromaPolicyStore(self.path)
            existing = load_manifest(self.manifest_path)
            if existing is not None and not rebuild:
                check_compatibility(existing, expected)
                store.verify(existing.generation, chunks, self.dimension)
                return "reused", existing
            embedder = self.embedder_factory()
            if (
                embedder.model_id != self.model_id
                or embedder.dimension != self.dimension
                or getattr(embedder, "requested_revision", None) != self.revision
                or getattr(embedder, "resolved_revision", None) != self.revision
            ):
                raise IndexErrorState("Embedding model identity or revision is incompatible")
            vectors = embedder.embed_passages([c.text for c in chunks])
            validate_vectors(vectors, self.dimension, len(chunks))
            generation = f"policy-{uuid.uuid4().hex}"
            store.create(generation)
            temp_manifest = self.path / f".{self.collection}.{uuid.uuid4().hex}.tmp"
            published = False
            try:
                store.write(generation, chunks, vectors)
                store.verify(generation, chunks, self.dimension)
                manifest = replace(expected, generation=generation)
                with temp_manifest.open("x", encoding="utf-8") as stream:
                    json.dump(asdict(manifest), stream, ensure_ascii=False, indent=2)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp_manifest, self.manifest_path)
                published = True
                return "built", manifest
            finally:
                temp_manifest.unlink(missing_ok=True)
                if not published:
                    store.delete(generation)
        finally:
            lock_path.unlink(missing_ok=True)
