"""CLI for validating and importing the synthetic operational CSV datasets."""

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from emporio.adapters.outbound.persistence.ingestion import IngestionError, ingest_dataset
from emporio.bootstrap import load_settings


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Importe os CSVs operacionais para SQLite.")
    parser.add_argument("--input-dir", type=Path, help="Diretório dos CSVs validados.")
    parser.add_argument("--database-url", help="URL SQLite; padrão DATABASE_URL da configuração.")
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Substitui a base somente após carga verificada.",
    )
    options = parser.parse_args(arguments)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    settings = load_settings()
    input_dir = options.input_dir or settings.raw_data_path
    database_url = options.database_url or settings.database_url
    try:
        counts = ingest_dataset(input_dir, database_url, rebuild=options.rebuild)
    except (IngestionError, OSError, ValueError) as error:
        logging.getLogger("emporio.persistence.ingestion").error("Ingestion failed: %s", error)
        return 1
    logging.getLogger("emporio.persistence.ingestion").info(
        "Ingestion completed (%s records): %s", sum(counts.values()), counts
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
