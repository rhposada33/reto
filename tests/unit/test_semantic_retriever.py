"""Semantic retrieval boundary tests without model loading."""

from unittest.mock import Mock

import pytest

from emporio.adapters.outbound.retrieval.embeddings import EmbeddingError
from emporio.adapters.outbound.retrieval.retriever import SemanticPolicyRetriever
from emporio.adapters.outbound.retrieval.vector_store import VectorMatch
from emporio.application.policies import SearchStorePolicies
from emporio.application.ports.retrieval import PolicyEmbeddingFailure, PolicyStorageFailure


def test_candidates_are_ordered_deduplicated_and_reused() -> None:
    embedder = Mock(dimension=3)
    embedder.embed_query.return_value = [1.0, 0.0, 0.0]
    store = Mock()
    late = VectorMatch("b", "texto B", "08", "Devoluções", "politica.pdf", 7, 7, 0.4)
    first = VectorMatch("a", "texto A", "02", "Horários", "politica.pdf", 3, 3, 0.1)
    store.query.return_value = (late, first, first)
    service = SearchStorePolicies(SemanticPolicyRetriever(embedder, store, "generation"))
    result = service.search(" horário ", 3)
    assert [p.chunk_id for p in result] == ["a", "b"]
    assert result[0].text == "texto A" and result[0].source_filename == "politica.pdf"
    assert result[0].page_start == 3 and result[0].distance == 0.1
    store.query.assert_called_with("generation", [1.0, 0.0, 0.0], 3, 3)
    service.search("outra")
    assert embedder.embed_query.call_count == 2
    for query, limit in ((" ", 1), ("x", 0), ("x", 11), ("x" * 2001, 1)):
        with pytest.raises(ValueError):
            service.search(query, limit)
    assert embedder.embed_query.call_count == 2


def test_empty_results_and_failures() -> None:
    embedder = Mock(dimension=3)
    embedder.embed_query.return_value = [1, 0, 0]
    store = Mock()
    store.query.return_value = ()
    retriever = SemanticPolicyRetriever(embedder, store, "generation")
    assert retriever.search("empty", 1) == ()
    embedder.embed_query.side_effect = EmbeddingError("internal")
    with pytest.raises(PolicyEmbeddingFailure):
        retriever.search("error", 1)
    embedder.embed_query.side_effect = None
    store.query.side_effect = RuntimeError("database error")
    with pytest.raises(PolicyStorageFailure):
        retriever.search("error", 1)
    store.query.side_effect = None
    store.query.return_value = (VectorMatch("x", "text", "", "title", "x.pdf", 1, 1, 0.1),)
    with pytest.raises(PolicyStorageFailure):
        retriever.search("error", 1)
