"""Unit tests for the local model boundary without model downloads."""

import math
from unittest.mock import Mock

import pytest

from emporio.adapters.outbound.retrieval.embeddings import EmbeddingError, LocalE5Embedder


class Counter:
    max_tokens = 512

    def count(self, text: str) -> int:
        return len(text.split()) + 2


class Model:
    max_seq_length = 512

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def get_embedding_dimension(self) -> int:
        return 384

    def encode(self, inputs, **kwargs):
        self.calls.append(inputs)
        assert kwargs["batch_size"] == 2 and kwargs["normalize_embeddings"] is True
        return [[1.0] + [0.0] * 383 for _ in inputs]


def build(model: Model) -> LocalE5Embedder:
    return LocalE5Embedder(
        revision="abc",
        batch_size=2,
        model_factory=lambda *a, **k: model,
        tokenizer_factory=lambda *a, **k: Counter(),
        snapshot_resolver=lambda **kwargs: "snapshot/abc",
    )


def test_prefixes_batch_and_reuse() -> None:
    model = Model()
    adapter = build(model)
    assert len(adapter.embed_passages(["08. Trocas\nPolítica", "02. Horários"])) == 2
    assert len(adapter.embed_query("Horário?")) == 384
    assert model.calls == [
        ["passage: 08. Trocas\nPolítica", "passage: 02. Horários"],
        ["query: Horário?"],
    ]


@pytest.mark.parametrize("text", ["", "  ", "query: abc", "passage: abc", "word " * 513])
def test_rejects_invalid_input(text: str) -> None:
    with pytest.raises(ValueError):
        build(Model()).embed_query(text)


def test_rejects_empty_batch() -> None:
    with pytest.raises(ValueError):
        build(Model()).embed_passages([])


@pytest.mark.parametrize(
    "vectors", [[], [[1.0]], [[math.nan] * 384], [[math.inf] * 384], [[0.0] * 384], [[2.0] * 384]]
)
def test_rejects_invalid_outputs(vectors) -> None:
    model = Model()
    model.encode = Mock(return_value=vectors)
    with pytest.raises(EmbeddingError):
        build(model).embed_query("hello")


def test_initialization_and_inference_failure() -> None:
    with pytest.raises(EmbeddingError):
        LocalE5Embedder(revision="abc", snapshot_resolver=Mock(side_effect=OSError("missing")))
    model = Model()
    model.encode = Mock(side_effect=RuntimeError("failed"))
    with pytest.raises(EmbeddingError):
        build(model).embed_query("hello")


def test_invalid_configuration() -> None:
    for kwargs in ({"batch_size": 0}, {"device": "cuda"}, {"model_id": "other"}):
        with pytest.raises(ValueError):
            LocalE5Embedder(revision="abc", **kwargs)
