"""
Beanie is the one way the application talks to MongoDB.

The raw collection skips Beanie's encoders and model parsing, so field aliases and ObjectId
handling have to be redone by hand at every call site — and each one is a place that drifts.
The scan covers every module under src/, wherever it lives.
"""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SRC = Path(__file__).resolve().parents[2] / "src"

RAW_COLLECTION_ACCESSORS = {"get_pymongo_collection", "get_motor_collection"}

#: Modules allowed to reach for the raw pymongo collection, each with the reason Beanie
#: cannot express what it does. Keep it empty unless there is no ODM way at all.
RAW_COLLECTION_ALLOWED: dict[str, str] = {}


def _raw_collection_calls(path: Path) -> list[int]:
    """Line numbers where a module calls one of the raw collection accessors."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in RAW_COLLECTION_ACCESSORS
    ]


# Scenario: no application module reaches for the raw collection
#   Given every module under src/
#   When their ASTs are scanned for get_pymongo_collection() / get_motor_collection()
#   Then no module outside RAW_COLLECTION_ALLOWED calls either of them
def test_no_application_module_reaches_for_the_raw_collection():
    offenders = {
        relative: lines
        for path in sorted(SRC.rglob("*.py"))
        if "__pycache__" not in path.parts
        and (relative := path.relative_to(SRC.parent).as_posix()) not in RAW_COLLECTION_ALLOWED
        and (lines := _raw_collection_calls(path))
    }

    assert offenders == {}, f"modules using the raw pymongo collection: {offenders}"
