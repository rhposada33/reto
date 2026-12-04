"""Framework-independent contracts for policy passage retrieval."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class PolicyPassage:
    """A retrieved candidate and its provenance; distance is not a probability."""

    text: str
    source_filename: str
    section_id: str
    section_title: str
    page_start: int
    page_end: int
    distance: float
    chunk_id: str


class PolicyIndexUnavailable(RuntimeError):
    """The policy index is missing, incompatible, or inaccessible."""


class PolicyEmbeddingFailure(RuntimeError):
    """The query embedding could not be generated."""


class PolicyStorageFailure(RuntimeError):
    """Policy candidate retrieval failed."""


class PolicyRetriever(Protocol):
    def search(self, query: str, top_k: int) -> tuple[PolicyPassage, ...]:
        """Return ordered candidate passages."""
        ...


class PassageEmbedder(Protocol):
    @property
    def model_id(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_passages(self, passages: list[str]) -> list[list[float]]: ...

    def embed_query(self, query: str) -> list[float]: ...
