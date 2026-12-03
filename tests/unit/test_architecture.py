"""Lightweight checks that domain source stays free of infrastructure imports."""

import ast
from pathlib import Path

from emporio.config import PROJECT_ROOT

PROHIBITED_ROOTS = {
    "chromadb",
    "fastapi",
    "google",
    "langchain",
    "langgraph",
    "pydantic",
    "sqlalchemy",
    "streamlit",
}


def test_domain_does_not_import_infrastructure_frameworks() -> None:
    domain_path = PROJECT_ROOT / "src" / "emporio" / "domain"
    for source_path in domain_path.rglob("*.py"):
        tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
        imported_roots = {
            node.module.split(".", maxsplit=1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        }
        imported_roots.update(
            alias.name.split(".", maxsplit=1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )
        assert imported_roots.isdisjoint(PROHIBITED_ROOTS), source_path
