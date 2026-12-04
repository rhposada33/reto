"""Command-line entry point for validating an existing synthetic dataset."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from emporio.bootstrap import load_settings
from scripts.dataset_validator import DatasetValidationError, validate_dataset

LOGGER = logging.getLogger("emporio.synthetic_data.validation")


def main(arguments: Sequence[str] | None = None) -> int:
    """Validate dataset files and report record counts."""
    parser = argparse.ArgumentParser(description="Valide os datasets sintéticos da loja.")
    parser.add_argument(
        "--input-dir",
        type=Path,
        help="Diretório dos dados; padrão RAW_DATA_PATH da configuração.",
    )
    options = parser.parse_args(arguments)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    try:
        settings = load_settings()
        data_dir = settings.raw_data_path if options.input_dir is None else options.input_dir
        counts = validate_dataset(data_dir)
    except (DatasetValidationError, OSError, ValueError) as error:
        LOGGER.error("Validação falhou: %s", error)
        return 1

    LOGGER.info("Dataset válido em %s: %s", data_dir.resolve(), counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
