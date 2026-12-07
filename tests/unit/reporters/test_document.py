"""The published JSON Schema of the documents ``--json`` prints is the one the document module's shapes give."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from tests.expected import assert_matches
from tlaup.reporters.document import SCHEMA_VERSION, json_schema

if TYPE_CHECKING:
    import pytest

SCHEMA_FILE = Path(__file__).resolve().parents[3] / "docs" / "reference" / "json-result.schema.json"


def test_the_published_schema_is_generated_from_the_shapes(request: pytest.FixtureRequest) -> None:
    text = json.dumps(json_schema(), indent=2, ensure_ascii=False) + "\n"
    assert_matches(text, SCHEMA_FILE, request)  # pytest --update-expected rewrites it


def test_the_schema_names_its_version_and_the_four_documents() -> None:
    schema = json_schema()
    assert str(SCHEMA_VERSION) in schema["title"]
    commands = {
        definition["properties"]["command"]["const"]
        for definition in schema["$defs"].values()
        if "command" in definition.get("properties", {})
    }
    assert commands == {"tlc", "tool list", "tool path", "module list"}
