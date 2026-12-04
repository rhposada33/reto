"""Generate local E5 vectors and report a small in-memory similarity smoke test."""

import math
import time

from emporio.adapters.outbound.retrieval.chunking import create_chunks
from emporio.adapters.outbound.retrieval.pdf_loader import extract_policy
from emporio.bootstrap import build_embedder, load_settings

QUESTIONS = (
    "Qual é o horário de funcionamento da loja?",
    "Quais formas de pagamento são aceitas?",
    "Posso devolver uma compra feita pela internet?",
    "Como funciona a garantia de um produto com defeito?",
    "Como acompanho a entrega do meu pedido?",
)


def main() -> None:
    settings = load_settings()
    start = time.perf_counter()
    model = build_embedder(settings)
    init_seconds = time.perf_counter() - start
    document = extract_policy(settings.raw_data_path / "politicas_da_loja.pdf")
    chunks = create_chunks(
        document,
        model.token_counter,
        size=settings.rag_chunk_size_tokens,
        overlap=settings.rag_chunk_overlap_tokens,
    )
    start = time.perf_counter()
    vectors = model.embed_passages([chunk.text for chunk in chunks])
    batch_seconds = time.perf_counter() - start
    norms = [math.sqrt(sum(x * x for x in vector)) for vector in vectors]
    print(
        f"Model={model.model_id} requested={model.requested_revision} "
        f"resolved={model.resolved_revision} device={model.device}"
    )
    print(
        f"Dimension={model.dimension} sequence_limit={model.max_sequence_length} "
        f"chunks={len(vectors)} norms={min(norms):.8f}..{max(norms):.8f}"
    )
    print(f"Initialization={init_seconds:.3f}s passage_batch={batch_seconds:.3f}s")
    for question in QUESTIONS:
        start = time.perf_counter()
        query = model.embed_query(question)
        elapsed = time.perf_counter() - start
        scores = [sum(a * b for a, b in zip(query, vector, strict=True)) for vector in vectors]
        best = max(range(len(scores)), key=scores.__getitem__)
        print(
            f"{question} -> section={chunks[best].section_id} "
            f"cosine={scores[best]:.4f} warm_query={elapsed:.3f}s"
        )


if __name__ == "__main__":
    main()
