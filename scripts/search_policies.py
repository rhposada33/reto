"""Search the local policy index and display retrieved candidate passages."""

import argparse
from collections.abc import Sequence

from emporio.application.ports.retrieval import (
    PolicyEmbeddingFailure,
    PolicyIndexUnavailable,
    PolicyStorageFailure,
)
from emporio.bootstrap import build_policy_search


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Busque trechos candidatos de políticas.")
    parser.add_argument("query", help="Pergunta sobre a política da loja.")
    parser.add_argument("--top-k", type=int, default=None)
    options = parser.parse_args(arguments)
    try:
        search = build_policy_search()
        passages = search.search(options.query, options.top_k)
    except (
        ValueError,
        PolicyEmbeddingFailure,
        PolicyIndexUnavailable,
        PolicyStorageFailure,
    ) as error:
        print(f"Policy search failed: {error}")
        return 1
    print(f"Consulta: {options.query}\nTrechos candidatos: {len(passages)}")
    for rank, passage in enumerate(passages, 1):
        print(f"\n{rank}. Seção {passage.section_id} — {passage.section_title}")
        print(
            f"{passage.source_filename}, páginas {passage.page_start}–{passage.page_end}, "
            f"distância cosseno {passage.distance:.6f}"
        )
        print(passage.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
