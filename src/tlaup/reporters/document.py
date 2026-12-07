"""The JSON documents that ``--json`` prints: their shapes, and the functions that build and write them.

The shapes below are the published schema; the JSON Schema file in the documentation is generated from them.
Within one ``SCHEMA_VERSION`` a field may be added but never removed or renamed. Every key is always present,
``None`` when it is not known.

``TypedDict`` comes from ``typing_extensions``: pydantic generates the schema only from that one on Python 3.11.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final, Literal

from typing_extensions import TypedDict

from tlaup.reporters.text import format_path
from tlaup_parse import one_line

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path
    from typing import IO

    from tlaup.errors import TlaupError
    from tlaup.reporters.base import RunInfo
    from tlaup.tlc.runner import RunOutcome
    from tlaup_parse import (
        CoverageItem,
        Diagnostic,
        FinalStats,
        Location,
        Progress,
        RunResult,
        TlcError,
        TlcMessage,
        Trace,
    )

SCHEMA_VERSION: Final = 1

Verdict = Literal["errors", "no-error", "no-error-bounded", "incomplete", "not-checked"]
Mode = Literal["breadth-first", "depth-first", "simulation"]
ErrorKind = Literal[
    "invariant",
    "deadlock",
    "property",
    "assertion",
    "assumption",
    "postcondition",
    "evaluation",
    "config",
    "parse",
    "exception",
    "usage",
    "other",
]
StopSignal = Literal["SIGINT", "SIGTERM", "SIGHUP"]


# tlaup tlc


class LocationDoc(TypedDict):
    module: str
    line: int
    column: int
    end_line: int | None
    end_column: int | None


class StateDoc(TypedDict):
    index: int  # as TLC numbered it
    action: str | None  # None for the initial state
    location: LocationDoc | None
    variables: dict[str, str]  # name to value, on one line, in TLC's order
    changed: list[str] | None  # the variables that differ from the state before; None for the initial state


class TraceDoc(TypedDict):
    states: list[StateDoc]
    loop_to: int | None  # the state a liveness counterexample returns to
    stuttering: bool  # it ends by stuttering


class ErrorDoc(TypedDict):
    kind: ErrorKind
    name: str | None  # the invariant or property, where TLC names it
    message: str  # TLC's opening message
    details: list[str]  # TLC's later messages that belong to this error
    trace: TraceDoc | None


class DiagnosticDoc(TypedDict):
    tool: Literal["sany", "pcal"]
    severity: Literal["error", "warning"]
    message: str
    module: str | None
    file: str | None  # as in the editor form: relative to the current folder when it is below it
    location: LocationDoc | None


class StatsDoc(TypedDict):
    total_states: int | None
    distinct_states: int | None
    queue: int | None  # states left on the queue
    state_depth: int | None


class CoverageDoc(TypedDict):
    kind: Literal["init", "action", "property", "variable", "expression"]
    name: str | None
    location: LocationDoc
    sub_location: LocationDoc | None
    count: int | None
    distinct: int | None
    depth: int


class BuildDoc(TypedDict):
    name: str  # "v1.7.4", "rolling"
    build: str  # the form a VERSION argument takes to name exactly this build: "v1.7.4@5a47802"
    commit: str | None
    calver: str | None


class RunBuildDoc(BuildDoc):
    tlc_version: str | None  # the version TLC printed: "2.19"


class JavaDoc(TypedDict):
    version: str | None


class TlaupErrorDoc(TypedDict):
    exit_code: int  # tlaup's: 3 to 5 (a usage error, 2, writes no document)
    message: str
    hint: str | None


class RunDocument(TypedDict):
    schema: int
    command: Literal["tlc"]
    build: RunBuildDoc | None  # None when tlaup failed before choosing one
    java: JavaDoc | None
    spec: str  # the spec file as resolved, relative to the current folder when it is below it; as typed if unresolved
    cfg: str | None  # None when none was named and TLC chose its own
    mode: Mode | None
    workers: int | None  # as TLC reported them
    seed: str | None  # TLC's random seed, as text: it is 64-bit, more than a JSON number keeps exactly everywhere
    fp: int | None  # the fingerprint index; None in simulation, which prints none
    verdict: Verdict
    exit_code: int | None  # TLC's; None when TLC did not run
    stopped_by: StopSignal | None
    resumed: bool
    counts_approximate: bool
    errors: list[ErrorDoc]
    warnings: list[str]
    sany: list[DiagnosticDoc]
    stats: StatsDoc | None  # TLC's final statistics; from its last progress report when it printed none
    coverage: list[CoverageDoc]
    started: str | None  # TLC's local time, "2026-11-14T22:25:56", no zone
    finished: str | None
    duration_ms: int | None
    tlaup_error: TlaupErrorDoc | None  # set when tlaup failed before TLC started, so only when not checked


# The lists


class ReleaseDoc(TypedDict):
    name: str
    published: str | None  # when the jar was uploaded, UTC
    prerelease: bool
    installed: bool  # an installed build is the one upstream publishes


class InstalledBuildDoc(BuildDoc):
    published: str | None
    pinned: bool
    upstream: Literal["same", "differs", "not-listed"] | None  # None when the release list was not read


class ToolListDocument(TypedDict):
    schema: int
    command: Literal["tool list"]
    release_list: Literal["online", "cached", "stale", "unavailable", "not-asked"]
    releases: list[ReleaseDoc]  # in the version order, rolling first
    builds: list[InstalledBuildDoc]  # in the same order, newest first within a name


class ToolPathDocument(TypedDict):
    schema: int
    command: Literal["tool path"]
    build: BuildDoc
    jar: str


class ModuleDoc(TypedDict):
    name: str
    built_at: str  # UTC, ISO 8601 with Z
    built_against: str | None  # the build its Java was compiled against; None without Java sources
    override_classes: list[str]


class ModuleListDocument(TypedDict):
    schema: int
    command: Literal["module list"]
    modules: list[ModuleDoc]  # in name order


# Building and writing

_MODES: Final[dict[str, Mode]] = {
    "exhaustive search": "breadth-first",
    "simulate": "simulation",
    "depth-first": "depth-first",
}
_SIGNALS: Final[dict[str, StopSignal]] = {"int": "SIGINT", "term": "SIGTERM", "hup": "SIGHUP"}
# The lines with which TLC introduces a trace; the trace says it, so they are not an error's details.
_TRACE_INTRODUCTIONS: Final = frozenset({2121, 2264})


def run_document(run: RunInfo, outcome: RunOutcome) -> RunDocument:
    """The document of a parsed run that started, whatever ended it."""
    result = outcome.result
    if result is None:  # a raw run parses nothing and is refused with --json; kept total for the type checker
        raise ValueError("a raw run has no document")  # noqa: TRY003
    build = run.build
    return {
        "schema": SCHEMA_VERSION,
        "command": "tlc",
        "build": {
            "name": build.name,
            "build": run.build_form,
            "commit": build.commit,
            "calver": build.calver,
            "tlc_version": None if result.tool is None else result.tool.version,
        },
        "java": {"version": run.java.version},
        "spec": format_path(run.spec, run.cwd),
        "cfg": None if run.cfg is None else format_path(run.cfg, run.cwd),
        "mode": None if result.mode is None else _MODES.get(result.mode),
        "workers": result.workers,
        "seed": result.seed,
        "fp": result.fp,
        "verdict": result.verdict.value,
        "exit_code": outcome.tool_exit_code,
        "stopped_by": None if outcome.stopped_by is None else _SIGNALS.get(outcome.stopped_by),
        "resumed": result.resumed,
        "counts_approximate": result.counts_approximate,
        "errors": [_error(error) for error in result.errors],
        "warnings": [*outcome.warnings, *(_message(message) for message in result.warnings)],
        "sany": [_diagnostic(diagnostic, run.cwd) for diagnostic in result.sany],
        "stats": _stats(result),
        "coverage": [_coverage(item) for item in result.coverage],
        "started": _time(result.started),
        "finished": _time(result.finished),
        "duration_ms": result.duration_ms,
        "tlaup_error": None,
    }


def not_checked_document(
    spec: str, cfg: str | None, build: RunBuildDoc | None, java: JavaDoc | None, error: TlaupError
) -> RunDocument:
    """The document of a run that failed in tlaup before TLC started: not checked, with tlaup's error.

    ``spec`` and ``cfg`` as ``RunDocument`` shows them; ``build`` and ``java`` as far as tlaup got.
    """
    return {
        "schema": SCHEMA_VERSION,
        "command": "tlc",
        "build": build,
        "java": java,
        "spec": spec,
        "cfg": cfg,
        "mode": None,
        "workers": None,
        "seed": None,
        "fp": None,
        "verdict": "not-checked",
        "exit_code": None,
        "stopped_by": None,
        "resumed": False,
        "counts_approximate": False,
        "errors": [],
        "warnings": [],
        "sany": [],
        "stats": None,
        "coverage": [],
        "started": None,
        "finished": None,
        "duration_ms": None,
        "tlaup_error": {"exit_code": error.exit_code, "message": error.message, "hint": error.hint},
    }


def write_document(stream: IO[str], document: Mapping[str, Any]) -> None:
    """One document on ``stream`` (stdout), indented by two spaces, written as it is: no console, so no markup and
    no wrapping."""
    import json  # noqa: PLC0415 - only a run that prints a document pays for it

    # ASCII with escapes: the stream's encoding is the locale's, which on Windows cannot write every character.
    stream.write(json.dumps(document, indent=2) + "\n")
    stream.flush()


def json_schema() -> dict[str, Any]:
    """The JSON Schema of the four documents, for the documentation."""
    from pydantic import TypeAdapter  # noqa: PLC0415 - the documentation's generator alone needs it

    documents = RunDocument | ToolListDocument | ToolPathDocument | ModuleListDocument
    schema: dict[str, Any] = TypeAdapter(documents).json_schema()
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": f"tlaup --json, schema {SCHEMA_VERSION}",
        **schema,
    }


def _time(text: str | None) -> str | None:
    """TLC's "2026-11-14 22:25:56" as "2026-11-14T22:25:56": its local time, with no zone, since it prints none."""
    return None if text is None else text.replace(" ", "T", 1)


def _message(message: TlcMessage) -> str:
    return "\n".join(message.text_lines())


def _location(location: Location | None) -> LocationDoc | None:
    if location is None:
        return None
    return {
        "module": location.module,
        "line": location.line,
        "column": location.column,
        "end_line": location.end_line,
        "end_column": location.end_column,
    }


def _trace(trace: Trace) -> TraceDoc:
    states: list[StateDoc] = []
    before = None
    for state in trace.states:
        values = {variable.name: variable.value for variable in state.variables}
        changed = None
        if before is not None:
            changed = [name for name, value in values.items() if before.get(name) != value]
        states.append(
            {
                "index": state.index,
                "action": state.action,
                "location": _location(state.location),
                "variables": {variable.name: one_line(variable.raw) for variable in state.variables},
                "changed": changed,
            }
        )
        before = values
    return {"states": states, "loop_to": trace.loop_to, "stuttering": trace.stuttering}


def _error(error: TlcError) -> ErrorDoc:
    return {
        "kind": error.kind.value,
        "name": error.name,
        "message": _message(error.message),
        "details": [_message(message) for message in error.related if message.code not in _TRACE_INTRODUCTIONS],
        "trace": None if error.trace is None else _trace(error.trace),
    }


def _diagnostic(diagnostic: Diagnostic, cwd: Path) -> DiagnosticDoc:
    return {
        "tool": diagnostic.tool,  # type: ignore[typeddict-item]  # "sany" or "pcal"
        "severity": diagnostic.severity,  # type: ignore[typeddict-item]  # "error" or "warning"
        "message": diagnostic.message,
        "module": diagnostic.module,
        "file": None if diagnostic.file is None else format_path(diagnostic.file, cwd),
        "location": _location(diagnostic.location),
    }


def _count(n: int | None) -> int | None:
    return None if n is None or n < 0 else n  # TLC prints -1 for a count it does not keep


def _stats(result: RunResult) -> StatsDoc | None:
    """TLC's final statistics; when it printed none, as in a run that was stopped, its last progress report."""
    stats: FinalStats | None = result.stats
    if stats is not None:
        return {
            "total_states": stats.total_states,
            "distinct_states": stats.distinct_states,
            "queue": stats.queue,
            "state_depth": stats.state_depth,
        }
    if not result.progress:
        return None
    last: Progress = result.progress[-1]
    return {
        "total_states": _count(last.generated),
        "distinct_states": _count(last.distinct),
        "queue": _count(last.queue),
        "state_depth": _count(last.diameter),
    }


def _coverage(item: CoverageItem) -> CoverageDoc:
    return {
        "kind": item.kind,  # type: ignore[typeddict-item]  # the parser's five words
        "name": item.name,
        "location": _location(item.location),  # type: ignore[typeddict-item]  # never None here
        "sub_location": _location(item.sub_location),
        "count": item.count,
        "distinct": item.distinct,
        "depth": item.depth,
    }
