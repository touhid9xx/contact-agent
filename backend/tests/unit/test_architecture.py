"""Onion + SPE architecture gate (mandatory, fails CI on violation).

Rules enforced via AST import inspection over backend/ (tests/ excluded):
- domain imports nothing above its layer and no I/O/framework libraries
- application imports domain (+ itself) only, no vendor SDKs
- interfaces never import infrastructure (ports/SPE only)
- infrastructure never imports interfaces
- core is a leaf: imports nothing from backend.*
- only composition imports infrastructure (SPE single wiring point)
- FastAPI() is constructed only in composition/app_factory.py
"""

import ast
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
TESTS_DIR = BACKEND_DIR / "tests"

DOMAIN_FORBIDDEN_THIRD_PARTY: frozenset[str] = frozenset(
    {
        "fastapi",
        "starlette",
        "uvicorn",
        "httpx",
        "redis",
        "celery",
        "kafka",
        "confluent_kafka",
        "aiokafka",
        "sqlalchemy",
        "alembic",
        "openai",
        "transformers",
        "torch",
        "spacy",
        "pdfplumber",
        "prometheus_client",
        "structlog",
        "passlib",
        "jwt",
        "cryptography",
        "pydantic",
        "pydantic_settings",
    }
)

APPLICATION_FORBIDDEN_THIRD_PARTY: frozenset[str] = frozenset(
    {
        "fastapi",
        "starlette",
        "uvicorn",
        "httpx",
        "redis",
        "celery",
        "kafka",
        "confluent_kafka",
        "aiokafka",
        "sqlalchemy",
        "alembic",
        "openai",
        "transformers",
        "torch",
        "spacy",
        "pdfplumber",
    }
)


def _source_files() -> list[Path]:
    return sorted(
        path
        for path in BACKEND_DIR.rglob("*.py")
        if TESTS_DIR not in path.parents and path.parent != TESTS_DIR
    )


def _layer_of(path: Path) -> str:
    relative = path.relative_to(BACKEND_DIR)
    return relative.parts[0] if relative.parts else ""


def _absolute_module(path: Path, level: int, module: str | None) -> str:
    if level == 0:
        # Absolute import (e.g. `from functools import ...`): already absolute.
        return module or ""
    relative = path.relative_to(BACKEND_DIR)
    package_parts = list(relative.parts[:-1])
    if level > 1:
        package_parts = package_parts[: -(level - 1)] if level - 1 <= len(package_parts) else []
    parts = ["backend", *package_parts]
    if module:
        parts.extend(module.split("."))
    return ".".join(parts)


def _imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.add(_absolute_module(path, node.level, node.module))
    return modules


def _is_backend_module(module: str) -> bool:
    return module == "backend" or module.startswith("backend.")


def _violations(layer: str) -> list[str]:
    violations: list[str] = []
    for path in _source_files():
        if _layer_of(path) != layer:
            continue
        for module in sorted(_imports_of(path)):
            top_level = module.split(".")[0]
            where = f"{path.relative_to(BACKEND_DIR)} imports {module}"
            if layer == "domain":
                if _is_backend_module(module) and not module.startswith("backend.domain"):
                    violations.append(f"domain must not import above its layer: {where}")
                elif not _is_backend_module(module) and top_level in DOMAIN_FORBIDDEN_THIRD_PARTY:
                    violations.append(f"domain must not import I/O/framework libs: {where}")
            elif layer == "application":
                if _is_backend_module(module) and not (
                    module.startswith("backend.domain") or module.startswith("backend.application")
                ):
                    violations.append(f"application may import domain only: {where}")
                elif (
                    not _is_backend_module(module)
                    and top_level in APPLICATION_FORBIDDEN_THIRD_PARTY
                ):
                    violations.append(f"application must not import vendor SDKs: {where}")
            elif layer == "interfaces":
                if module.startswith("backend.infrastructure"):
                    violations.append(f"interfaces must not import infrastructure: {where}")
            elif layer == "infrastructure":
                if module.startswith("backend.interfaces"):
                    violations.append(f"infrastructure must not import interfaces: {where}")
            elif layer == "core":
                # Leaf = depends on no OTHER layer; same-layer (backend.core.*)
                # imports are legal (e.g. encryption resolving Settings).
                if _is_backend_module(module) and not module.startswith("backend.core"):
                    violations.append(f"core is a leaf and imports no other layers: {where}")
    return violations


def test_domain_imports_nothing_above_its_layer() -> None:
    assert _violations("domain") == []


def test_application_imports_domain_only() -> None:
    assert _violations("application") == []


def test_interfaces_never_import_infrastructure() -> None:
    assert _violations("interfaces") == []


def test_infrastructure_never_imports_interfaces() -> None:
    assert _violations("infrastructure") == []


def test_core_is_a_leaf_layer() -> None:
    assert _violations("core") == []


def test_only_composition_imports_infrastructure() -> None:
    offenders: list[str] = []
    for path in _source_files():
        # composition wires infrastructure; infrastructure may import itself;
        # alembic/env.py is migration TOOLING (imports models for metadata),
        # not runtime wiring — same exemption class as tests/.
        if _layer_of(path) in {"composition", "infrastructure", "alembic"}:
            continue
        for module in sorted(_imports_of(path)):
            if module.startswith("backend.infrastructure"):
                offenders.append(
                    f"{path.relative_to(BACKEND_DIR)} imports {module} "
                    "(only composition may import infrastructure)"
                )
    assert offenders == []


def test_fastapi_constructed_only_in_app_factory() -> None:
    allowed = BACKEND_DIR / "composition" / "app_factory.py"
    offenders: list[str] = []
    for path in _source_files():
        if path == allowed:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            is_fastapi_call = (isinstance(func, ast.Name) and func.id == "FastAPI") or (
                isinstance(func, ast.Attribute) and func.attr == "FastAPI"
            )
            if is_fastapi_call:
                offenders.append(
                    f"{path.relative_to(BACKEND_DIR)} constructs FastAPI() "
                    "(only composition/app_factory.py may)"
                )
    assert offenders == []
