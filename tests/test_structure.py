import ast
from pathlib import Path

ROOT = Path(__file__).parent.parent


def imported_packages(folder):
    for path in (ROOT / folder).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                yield from (alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                yield node.module.split(".")[0]


def test_dependances_entre_dossiers():
    assert "bleak" in set(imported_packages("lego_hub"))  # la lecture fonctionne
    assert not {"car", "tools", "dashboard"} & set(imported_packages("lego_hub"))
    assert not {"car", "tools"} & set(imported_packages("dashboard"))
    assert "tools" not in set(imported_packages("car"))
