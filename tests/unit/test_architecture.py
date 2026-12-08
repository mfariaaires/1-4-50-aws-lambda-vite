"""Dependency rule of the layered architecture, checked statically on the AST.

domain      -> (standard library only)
application -> domain
infrastructure and interfaces are outer layers that inner layers must never import.
"""

import ast
from pathlib import Path

import pytest

LAMBDA_DIR = Path(__file__).resolve().parents[2] / "lambda"
OUTER_LAYERS = {"infrastructure", "interfaces", "handler"}
DRIVERS = {"boto3", "botocore", "pymongo", "bson", "mongomock", "moto"}


def imported_roots(path: Path) -> set[str]:
    """Top-level package names imported by a module (absolute imports only)."""
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path.name}: relative imports are not used in this project"
            roots.add((node.module or "").split(".")[0])
    return roots


def modules_of(layer: str) -> list[Path]:
    modules = sorted((LAMBDA_DIR / layer).glob("*.py"))
    assert modules, f"no modules found in lambda/{layer}"
    return modules


@pytest.mark.parametrize("module", modules_of("domain"), ids=lambda p: p.name)
def test_domain_is_independent_of_every_other_layer(module):
    forbidden = imported_roots(module) & (OUTER_LAYERS | DRIVERS | {"application"})
    assert not forbidden, f"domain/{module.name} imports {sorted(forbidden)}"


@pytest.mark.parametrize("module", modules_of("application"), ids=lambda p: p.name)
def test_application_depends_only_on_domain(module):
    forbidden = imported_roots(module) & (OUTER_LAYERS | DRIVERS)
    assert not forbidden, f"application/{module.name} imports {sorted(forbidden)}"


def test_detector_catches_a_violation(tmp_path):
    """Guard against a silently broken check (e.g. a parser that finds nothing)."""
    bad = tmp_path / "bad.py"
    bad.write_text(
        "import boto3\nfrom infrastructure.factory import create_repository\n", encoding="utf-8"
    )
    assert imported_roots(bad) >= {"boto3", "infrastructure"}
