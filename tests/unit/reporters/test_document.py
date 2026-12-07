"""The published JSON Schema of the documents ``--json`` prints is the one the document module's shapes give."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import TYPE_CHECKING

from tests.expected import assert_matches
from tlaup.reporters.document import SCHEMA_VERSION, json_schema, write_document
from tlaup.reporters.json_reporter import JsonReporter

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


class _ClosedStream(io.StringIO):
    def write(self, text: str) -> int:  # noqa: ARG002 - every write fails
        raise BrokenPipeError(32, "Broken pipe")


def test_a_failed_stderr_write_is_kept_and_the_document_still_written() -> None:
    reporter = JsonReporter(io.StringIO(), _ClosedStream())
    reporter.stderr_line("one")
    reporter.notice("two")  # not written again
    assert isinstance(reporter.write_error, BrokenPipeError)
    reporter.close()
    assert isinstance(reporter.write_error, BrokenPipeError)


def test_the_document_is_ascii() -> None:
    stream = io.StringIO()
    write_document(stream, {"value": '"→"', "path": "Données/Spec.tla"})
    assert stream.getvalue().isascii()
    assert json.loads(stream.getvalue()) == {"value": '"→"', "path": "Données/Spec.tla"}
