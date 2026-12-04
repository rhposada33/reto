"""Lightweight checks that domain source stays free of infrastructure imports."""

import ast

from emporio.config import PROJECT_ROOT

PROHIBITED_ROOTS = {
    "chromadb",
    "fastapi",
    "fitz",
    "google",
    "langchain",
    "langchain_google_genai",
    "langgraph",
    "pymupdf",
    "pydantic",
    "sentence_transformers",
    "sqlalchemy",
    "streamlit",
}


def imported_roots(source: str, filename: str) -> set[str]:
    """Return top-level modules imported anywhere in a Python source file."""
    tree = ast.parse(source, filename=filename)
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".", maxsplit=1)[0])
        elif isinstance(node, ast.Import):
            roots.update(alias.name.split(".", maxsplit=1)[0] for alias in node.names)
    return roots


def test_domain_does_not_import_infrastructure_frameworks() -> None:
    domain_path = PROJECT_ROOT / "src" / "emporio" / "domain"
    for source_path in domain_path.rglob("*.py"):
        roots = imported_roots(source_path.read_text(encoding="utf-8"), str(source_path))
        assert roots.isdisjoint(PROHIBITED_ROOTS), source_path


def test_application_repository_contracts_do_not_import_infrastructure() -> None:
    ports_path = PROJECT_ROOT / "src" / "emporio" / "application"
    for source_path in ports_path.rglob("*.py"):
        assert "emporio.adapters" not in source_path.read_text(encoding="utf-8")
        roots = imported_roots(source_path.read_text(encoding="utf-8"), str(source_path))
        assert roots.isdisjoint(PROHIBITED_ROOTS), source_path


def test_architecture_import_scan_catches_nested_and_from_imports() -> None:
    source = """
def nested():
    import langgraph.graph
from sentence_transformers import SentenceTransformer
"""

    assert imported_roots(source, "example.py") == {"langgraph", "sentence_transformers"}
