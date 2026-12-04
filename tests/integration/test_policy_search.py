"""Application to ChromaDB integration using deterministic embeddings."""

from pathlib import Path

import pytest
from test_policy_index import SOURCE, Embedder, indexer

from emporio.adapters.outbound.retrieval.retriever import SemanticPolicyRetriever
from emporio.adapters.outbound.retrieval.vector_store import IndexErrorState
from emporio.application.policies import SearchStorePolicies


class QueryEmbedder(Embedder):
    def embed_query(self, query: str) -> list[float]:
        return [1.0, 0.0, 0.0]


def test_full_search_path_and_index_compatibility(tmp_path: Path) -> None:
    index = indexer(tmp_path / "store")
    with pytest.raises(IndexErrorState, match="missing"):
        index.open_validated(SOURCE)
    assert not (tmp_path / "store").exists()
    index.build(SOURCE)
    store, manifest = index.open_validated(SOURCE)
    service = SearchStorePolicies(
        SemanticPolicyRetriever(QueryEmbedder(), store, manifest.generation)
    )
    for query in ("horário", "pagamento"):
        results = service.search(query, 3)
        assert len(results) == 3
        assert all(
            p.source_filename == "politicas_da_loja.pdf" and p.page_start > 0 for p in results
        )
        assert [p.distance for p in results] == sorted(p.distance for p in results)
    incompatible = indexer(tmp_path / "store", revision="different")
    with pytest.raises(IndexErrorState, match="incompatible"):
        incompatible.open_validated(SOURCE)
