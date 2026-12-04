"""Local ChromaDB operations with explicit embeddings and typed results."""

import math
from dataclasses import asdict, dataclass
from pathlib import Path

import chromadb
from chromadb.config import Settings
from chromadb.errors import NotFoundError

from emporio.adapters.outbound.retrieval.chunking import PolicyChunk
from emporio.adapters.outbound.retrieval.embeddings import NORM_TOLERANCE


class IndexErrorState(RuntimeError):
    """An index is missing, incompatible, or failed integrity validation."""


@dataclass(frozen=True, slots=True)
class VectorMatch:
    chunk_id: str
    text: str
    section_id: str
    section_title: str
    source_filename: str
    page_start: int
    page_end: int
    distance: float


def validate_vectors(vectors: list[list[float]], dimension: int, count: int) -> None:
    if len(vectors) != count or dimension < 1:
        raise ValueError("Embedding count or dimension is invalid")
    for vector in vectors:
        if len(vector) != dimension or not all(math.isfinite(float(x)) for x in vector):
            raise ValueError("Embedding contains invalid values or dimensions")
        norm = math.sqrt(sum(float(x) ** 2 for x in vector))
        if not math.isclose(norm, 1.0, rel_tol=NORM_TOLERANCE, abs_tol=NORM_TOLERANCE):
            raise ValueError("Embedding must be L2 normalized")


def metadata_for(chunk: PolicyChunk) -> dict[str, str | int]:
    data = asdict(chunk)
    data.pop("text")
    data.pop("chunk_id")
    # An empty string encodes a genuinely absent optional document version.
    data["document_version"] = data["document_version"] or ""
    return data


class ChromaPolicyStore:
    def __init__(self, path: Path) -> None:
        self._client = chromadb.PersistentClient(
            path=str(path), settings=Settings(anonymized_telemetry=False)
        )

    def create(self, name: str) -> None:
        self._client.create_collection(
            name=name, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
        )

    def delete(self, name: str) -> None:
        self._client.delete_collection(name=name)

    def _collection(self, name: str):
        try:
            collection = self._client.get_collection(name=name, embedding_function=None)
        except (ValueError, KeyError, NotFoundError) as error:
            raise IndexErrorState("Published policy collection is unavailable") from error
        hnsw = collection.configuration.get("hnsw") or {}
        if hnsw.get("space") != "cosine":
            raise IndexErrorState("Policy collection has an incompatible distance metric")
        return collection

    def write(self, name: str, chunks: tuple[PolicyChunk, ...], vectors: list[list[float]]) -> None:
        collection = self._collection(name)
        collection.add(
            ids=[c.chunk_id for c in chunks],
            documents=[c.text for c in chunks],
            embeddings=vectors,
            metadatas=[metadata_for(c) for c in chunks],
        )

    def verify(self, name: str, chunks: tuple[PolicyChunk, ...], dimension: int) -> None:
        collection = self._collection(name)
        if collection.count() != len(chunks):
            raise IndexErrorState("Policy index record count is inconsistent")
        rows = collection.get(include=["documents", "metadatas", "embeddings"])
        ids = rows["ids"]
        if len(set(ids)) != len(ids) or set(ids) != {c.chunk_id for c in chunks}:
            raise IndexErrorState("Policy index identifiers are inconsistent")
        docs, metas, embeddings = rows["documents"], rows["metadatas"], rows["embeddings"]
        if docs is None or metas is None or embeddings is None:
            raise IndexErrorState("Policy index records are incomplete")
        expected = {c.chunk_id: c for c in chunks}
        vectors = []
        for index, chunk_id in enumerate(ids):
            chunk = expected[chunk_id]
            if docs[index] != chunk.text or metas[index] != metadata_for(chunk):
                raise IndexErrorState("Policy index content or provenance is inconsistent")
            vectors.append([float(x) for x in embeddings[index]])
        try:
            validate_vectors(vectors, dimension, len(chunks))
        except ValueError as error:
            raise IndexErrorState("Policy index vectors are inconsistent") from error

    def query(
        self, name: str, vector: list[float], dimension: int, limit: int = 5
    ) -> tuple[VectorMatch, ...]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Invalid result limit")
        validate_vectors([vector], dimension, 1)
        collection = self._collection(name)
        if not collection.count():
            return ()
        rows = collection.query(
            query_embeddings=[vector],
            n_results=min(limit, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        docs, metas, distances = rows["documents"], rows["metadatas"], rows["distances"]
        if docs is None or metas is None or distances is None:
            raise IndexErrorState("Policy search returned incomplete metadata")
        try:
            for meta in metas[0]:
                if any(
                    not isinstance(meta.get(key), str) or not meta.get(key)
                    for key in ("section_id", "section_title", "source_filename")
                ):
                    raise ValueError("Missing required policy metadata")
                if Path(str(meta["source_filename"])).name != meta["source_filename"]:
                    raise ValueError("Invalid source filename")
            matches = [
                VectorMatch(
                    id_,
                    text,
                    str(meta["section_id"]),
                    str(meta["section_title"]),
                    str(meta["source_filename"]),
                    int(meta["page_start"]),
                    int(meta["page_end"]),
                    float(distance),
                )
                for id_, text, meta, distance in zip(
                    rows["ids"][0], docs[0], metas[0], distances[0], strict=True
                )
            ]
        except (KeyError, TypeError, ValueError) as error:
            raise IndexErrorState("Policy search returned invalid metadata") from error
        return tuple(sorted(matches, key=lambda item: (item.distance, item.chunk_id)))
