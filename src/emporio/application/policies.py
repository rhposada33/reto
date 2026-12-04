"""Validated search for candidate passages from store policy documents."""

from dataclasses import dataclass

from emporio.application.ports.retrieval import PolicyPassage, PolicyRetriever


@dataclass(frozen=True, slots=True)
class SearchStorePolicies:
    retriever: PolicyRetriever
    default_top_k: int = 5
    max_top_k: int = 10
    max_query_length: int = 2000

    def __post_init__(self) -> None:
        if not 1 <= self.default_top_k <= self.max_top_k or self.max_query_length < 1:
            raise ValueError("Invalid policy search limits")

    def search(self, query: str, top_k: int | None = None) -> tuple[PolicyPassage, ...]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("A nonempty policy query is required")
        if len(query) > self.max_query_length:
            raise ValueError("Policy query exceeds the maximum length")
        limit = self.default_top_k if top_k is None else top_k
        if type(limit) is not int or not 1 <= limit <= self.max_top_k:
            raise ValueError("Invalid policy result limit")
        return self.retriever.search(query.strip(), limit)
