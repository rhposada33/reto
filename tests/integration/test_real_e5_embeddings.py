"""Opt-in local-only real model check."""

import math

import pytest

from emporio.adapters.outbound.retrieval.chunking import create_chunks
from emporio.adapters.outbound.retrieval.pdf_loader import extract_policy
from emporio.bootstrap import build_embedder, load_settings


@pytest.mark.real_embedding
def test_real_e5_policy_vectors() -> None:
    settings = load_settings()
    model = build_embedder(settings)
    document = extract_policy(settings.raw_data_path / "politicas_da_loja.pdf")
    chunks = create_chunks(document, model.token_counter)
    vectors = model.embed_passages([chunk.text for chunk in chunks])
    vectors.append(model.embed_query("Quais são os horários da loja?"))
    assert len(chunks) == 11 and model.dimension == 384 and model.max_sequence_length == 512
    assert model.resolved_revision == settings.embedding_model_revision
    assert all(len(v) == 384 and all(math.isfinite(x) for x in v) for v in vectors)
    assert all(math.isclose(sum(x * x for x in v), 1, abs_tol=1e-4) for v in vectors)
