"""Semantic policy candidate retrieval from one validated index generation."""

import math
from typing import Protocol

from emporio.adapters.outbound.retrieval.vector_store import VectorMatch
from emporio.application.ports.retrieval import (
    PassageEmbedder,
    PolicyEmbeddingFailure,
    PolicyPassage,
    PolicyStorageFailure,
)


class VectorSearch(Protocol):
    def query(
        self, name: str, vector: list[float], dimension: int, limit: int = 5
    ) -> tuple[VectorMatch, ...]: ...


class SemanticPolicyRetriever:
    """Reuse an embedder and a previously validated immutable collection generation."""

    def __init__(self, embedder: PassageEmbedder, store: VectorSearch, generation: str) -> None:
        self._embedder = embedder
        self._store = store
        self._generation = generation

    def search(self, query: str, top_k: int) -> tuple[PolicyPassage, ...]:
        try:
            vector = self._embedder.embed_query(query)
        except ValueError:
            raise
        except Exception as error:
            raise PolicyEmbeddingFailure("Policy query embedding failed") from error
        try:
            matches = self._store.query(self._generation, vector, self._embedder.dimension, top_k)
            results = []
            seen: set[str] = set()
            for match in sorted(matches, key=lambda row: (row.distance, row.chunk_id)):
                if (
                    not match.chunk_id
                    or not match.text
                    or not match.source_filename
                    or not match.section_id
                    or not match.section_title
                    or match.page_start < 1
                    or match.page_end < match.page_start
                    or not math.isfinite(match.distance)
                ):
                    raise ValueError("Invalid policy passage metadata")
                if match.chunk_id in seen:
                    continue
                seen.add(match.chunk_id)
                results.append(
                    PolicyPassage(
                        text=match.text,
                        source_filename=match.source_filename,
                        section_id=match.section_id,
                        section_title=match.section_title,
                        page_start=match.page_start,
                        page_end=match.page_end,
                        distance=match.distance,
                        chunk_id=match.chunk_id,
                    )
                )
            return tuple(results)
        except Exception as error:
            raise PolicyStorageFailure("Policy candidate retrieval failed") from error
