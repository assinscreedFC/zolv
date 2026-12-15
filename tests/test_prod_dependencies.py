"""Les imports de module de src/ doivent être couverts par les dépendances de prod.

Le Dockerfile installe avec `uv sync --no-dev` : les groupes (dev, eval, obs) n'y sont pas.
Régression du 2026-06-16 : src/agent/graph.py importait opentelemetry au niveau module
alors que le paquet n'était que dans le groupe `obs` -> l'API plantait au démarrage.
"""

import ast
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _main_dependency_names() -> set[str]:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    names = set()
    for spec in pyproject["project"]["dependencies"]:
        name = spec.split(";")[0]
        for sep in ("[", "=", "<", ">", "!", "~"):
            name = name.split(sep)[0]
        names.add(name.strip().lower())
    return names


def _module_level_imports(root_module: str) -> list[str]:
    hits = []
    for path in (ROOT / "src").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module:
                module = node.module
            elif isinstance(node, ast.Import):
                module = node.names[0].name
            else:
                continue
            if module.split(".")[0] == root_module:
                hits.append(str(path.relative_to(ROOT)))
    return hits


def test_module_level_opentelemetry_import_is_a_prod_dependency():
    importers = _module_level_imports("opentelemetry")

    assert importers, "plus aucun import module-level d'opentelemetry : supprimer ce test"
    assert "opentelemetry-api" in _main_dependency_names(), (
        f"{importers} importent opentelemetry au niveau module, "
        "mais opentelemetry-api n'est pas dans [project].dependencies"
    )
