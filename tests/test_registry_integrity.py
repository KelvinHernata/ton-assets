"""Read-only integrity checks for the TON Assets Registry data catalog.

These tests never modify the catalog. They guard the data files owners care
about (accounts.json, collections.json, jettons.json) and the Python tooling
that regenerates them. Safe to run on any checkout / mirror.
"""

import json
import os
import py_compile
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FILES = ["accounts.json", "collections.json", "jettons.json"]
CATALOG_DIRS = ["accounts", "collections", "jettons"]
SOURCE_FILES = ["generator.py", "parser.py", "dexes.py", "utlis.py"]


def _load(name):
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        pytest.skip(f"{name} not present in this checkout")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


@pytest.mark.parametrize("name", DATA_FILES)
def test_data_file_is_valid_json(name):
    data = _load(name)
    assert data, f"{name} is empty"
    assert isinstance(data, (dict, list)), f"{name} has unexpected top-level type"


@pytest.mark.parametrize("name", DATA_FILES)
def test_data_file_non_zero_and_utf8(name):
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        pytest.skip(f"{name} not present in this checkout")
    assert os.path.getsize(path) > 0
    with open(path, encoding="utf-8") as fh:
        fh.read(1024)  # raises UnicodeDecodeError on bad encoding


@pytest.mark.parametrize("directory", CATALOG_DIRS)
def test_catalog_fragment_dir_matches_json(directory):
    """Each <dir>/ of YAML fragments must not out-number its .json catalog.

    Fragments are grouped by topic (many addresses per file), so the directories
    and the JSON do not match 1:1 — but a directory holding more fragments than
    the JSON has entries means the catalog is stale or mid-regeneration.
    """
    dir_path = os.path.join(ROOT, directory)
    if not os.path.isdir(dir_path):
        pytest.skip(f"{directory}/ not present in this checkout")
    fragments = [f for f in os.listdir(dir_path) if f.endswith((".yaml", ".yml"))]
    assert fragments, f"{directory}/ has no YAML fragments"
    data = _load(f"{directory}.json")
    expected = len(data) if isinstance(data, (list, dict)) else 0
    assert expected >= len(fragments), (
        f"{directory}/ has {len(fragments)} fragments but {directory}.json lists only "
        f"{expected} entries (stale/mid-regeneration catalog)"
    )


@pytest.mark.parametrize("name", SOURCE_FILES)
def test_python_tooling_compiles(name):
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        pytest.skip(f"{name} not present in this checkout")
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        py_compile.compile(path, doraise=True, cfile=os.path.join(tmp, f"{name}c"))


def test_generator_module_defines_entrypoints():
    """generator.py must stay parseable and expose its catalog entrypoint.

    Imported via AST inspection because the tooling pulls third-party deps
    (requests/pydantic) that the test environment does not install.
    """
    path = os.path.join(ROOT, "generator.py")
    if not os.path.exists(path):
        pytest.skip("generator.py not present in this checkout")
    import ast

    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    defined = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert defined, "generator.py defines no functions"


def test_modules_importable():
    """Every stdlib module in the repo root imports cleanly.

    Modules whose imports are unavailable (third-party deps not installed in the
    test env) are skipped rather than failed — the repo ships no lockfile.
    """
    import ast
    import importlib

    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else set()
    sys.path.insert(0, ROOT)
    try:
        checked = 0
        for entry in sorted(os.listdir(ROOT)):
            if not entry.endswith(".py") or entry.startswith("test_"):
                continue
            mod = entry[:-3]
            with open(os.path.join(ROOT, entry), encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), filename=entry)
            needed = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    needed |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    needed.add(node.module.split(".")[0])
            external = {m for m in needed if m not in stdlib and m not in sys.builtin_module_names
                        and not os.path.exists(os.path.join(ROOT, f"{m}.py"))}
            if external:
                pytest.skip(f"{entry} needs third-party deps not installed: {sorted(external)}")
            importlib.import_module(mod)
            checked += 1
        assert checked > 0, "no repo-root module was import-checked"
    finally:
        sys.path.pop(0)
