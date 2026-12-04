"""Command-line entry point for the reproducible synthetic data generator."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from emporio.bootstrap import load_settings
from scripts.dataset_validator import DatasetValidationError
from scripts.synthetic_data import generate_dataset

LOGGER = logging.getLogger("emporio.synthetic_data")


def main(arguments: Sequence[str] | None = None) -> int:
    """Parse generation options and invoke the validated generator."""
    parser = argparse.ArgumentParser(
        description="Gere datasets e políticas fictícias para a avaliação técnica."
    )
    parser.add_argument("--seed", type=int, help="Semente aleatória; padrão da configuração.")
    parser.add_argument(
        "--reference-date",
        type=_parse_date,
        help="Data de referência ISO 8601; padrão da configuração.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Diretório de saída; padrão RAW_DATA_PATH da configuração.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Permite substituir os arquivos com os mesmos nomes no diretório de saída.",
    )
    options = parser.parse_args(arguments)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

    try:
        settings = load_settings()
        seed = settings.synthetic_data_seed if options.seed is None else options.seed
        reference_date = (
            settings.synthetic_reference_date
            if options.reference_date is None
            else options.reference_date
        )
        output_dir = settings.raw_data_path if options.output_dir is None else options.output_dir
        generate_dataset(output_dir, seed, reference_date, overwrite=options.overwrite)
    except (DatasetValidationError, FileExistsError, OSError, ValueError) as error:
        LOGGER.error("Geração sintética não concluída: %s", error)
        return 1

    LOGGER.info(
        "Datasets sintéticos gerados e validados em %s (seed=%d, reference_date=%s)",
        output_dir.resolve(),
        seed,
        reference_date.isoformat(),
    )
    return 0


def _parse_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use uma data ISO 8601 no formato YYYY-MM-DD.") from error
    if parsed.isoformat() != value:
        raise argparse.ArgumentTypeError("Use uma data ISO 8601 no formato YYYY-MM-DD.")
    return parsed


if __name__ == "__main__":
    raise SystemExit(main())
