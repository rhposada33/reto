"""Command-line behavior for the operational CSV ingestion entry point."""

from pathlib import Path
from types import SimpleNamespace

from scripts import ingest_data

from emporio.adapters.outbound.persistence.ingestion import IngestionError


def test_ingestion_cli_passes_options_and_reports_success(monkeypatch, tmp_path):
    received: dict[str, object] = {}

    def fake_ingest(input_dir: Path, database_url: str, *, rebuild: bool):
        received.update(input_dir=input_dir, database_url=database_url, rebuild=rebuild)
        return {"products": 3}

    monkeypatch.setattr(
        ingest_data,
        "load_settings",
        lambda: SimpleNamespace(
            raw_data_path=tmp_path / "configured", database_url="sqlite:///configured.db"
        ),
    )
    monkeypatch.setattr(ingest_data, "ingest_dataset", fake_ingest)

    result = ingest_data.main(
        [
            "--input-dir",
            str(tmp_path / "custom"),
            "--database-url",
            "sqlite:///custom.db",
            "--rebuild",
        ]
    )

    assert result == 0
    assert received == {
        "input_dir": tmp_path / "custom",
        "database_url": "sqlite:///custom.db",
        "rebuild": True,
    }


def test_ingestion_cli_returns_nonzero_for_ingestion_failure(monkeypatch):
    monkeypatch.setattr(
        ingest_data,
        "load_settings",
        lambda: SimpleNamespace(raw_data_path=Path("data/raw"), database_url="sqlite:///data.db"),
    )

    def fail_ingestion(*args, **kwargs):
        raise IngestionError("invalid source data")

    monkeypatch.setattr(ingest_data, "ingest_dataset", fail_ingestion)
    assert ingest_data.main([]) == 1
