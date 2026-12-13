"""Production code must never import the regex fixtures (a regex extractor is what scoring penalises).

Scans every .py file under code/ outside tests/ for any import of the fixtures package or module.
"""
import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.fast
CODE = Path(__file__).resolve().parents[1]
FORBIDDEN = ("fixtures", "constraint_fixtures", "tests")


def _imports(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom):
            yield node.module or ""
        elif isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in (
                "import_module", "__import__") and node.args and isinstance(node.args[0], ast.Constant):
            yield str(node.args[0].value)


def test_no_production_module_imports_test_fixtures():
    bad = []
    for path in CODE.rglob("*.py"):
        rel = path.relative_to(CODE)
        if rel.parts[0] in ("tests", ".venv") or "__pycache__" in rel.parts:
            continue
        for name in _imports(path):
            if any(name == f or name.startswith(f + ".") or name.endswith("." + f) for f in FORBIDDEN):
                bad.append(f"{rel}: imports {name}")
        if "constraint_fixtures" in path.read_text(encoding="utf-8"):
            bad.append(f"{rel}: mentions constraint_fixtures")
    assert not bad, bad


def test_guard_catches_a_violation(tmp_path):
    f = tmp_path / "x.py"
    f.write_text("from fixtures.constraint_fixtures import extract\n")
    assert any("constraint_fixtures" in n for n in _imports(f))
