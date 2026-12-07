"""The JSON documents that ``--json`` prints: their shapes, and the functions that build and write them.

The shapes below are the published schema; the JSON Schema file in the documentation is generated from them.
Within one ``SCHEMA_VERSION`` a field may be added but never removed or renamed. Every key is always present,
``None`` when it is not known.

``TypedDict`` comes from ``typing_extensions``: pydantic generates the schema only from that one on Python 3.11.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final, Literal

from typing_extensions import TypedDict

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import TextIO

    from tlaup.errors import TlaupError
    from tlaup.reporters.base import RunInfo
    from tlaup.tlc.runner import RunOutcome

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


def run_document(run: RunInfo, outcome: RunOutcome) -> RunDocument:
    """The document of a parsed run that started, whatever ended it."""
    raise NotImplementedError


def not_checked_document(
    spec: str, cfg: str | None, build: RunBuildDoc | None, java: JavaDoc | None, error: TlaupError
) -> RunDocument:
    """The document of a run that failed in tlaup before TLC started: not checked, with tlaup's error.

    ``spec`` and ``cfg`` as ``RunDocument`` shows them; ``build`` and ``java`` as far as tlaup got.
    """
    raise NotImplementedError


def write_document(stream: TextIO, document: Mapping[str, Any]) -> None:
    """One document on ``stream`` (stdout), indented by two spaces, written as it is: no console, so no markup and
    no wrapping."""
    raise NotImplementedError


def json_schema() -> dict[str, Any]:
    """The JSON Schema of the four documents, for the documentation."""
    raise NotImplementedError
