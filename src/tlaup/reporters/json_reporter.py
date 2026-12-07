"""The reporter of ``tlaup tlc --json``: plain progress on stderr while TLC runs, one document on stdout at the end.

It holds no result of its own: the document is built at ``finish`` from the run and its outcome. It writes to the
plain streams it is given and never loads Rich.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import TextIO

    from tlaup.reporters.base import Reporter, RunInfo
    from tlaup.tlc.runner import RunOutcome
    from tlaup_parse import Event, RunResult


class JsonReporter:
    """Writes progress, the spec's own output, TLC's stderr and tlaup's notices to stderr as they come, and the
    document to stdout at ``finish``."""

    write_error: OSError | None

    def __init__(self, stdout: TextIO, stderr: TextIO) -> None:
        raise NotImplementedError

    def start(self, run: RunInfo) -> None:
        raise NotImplementedError

    def handle(self, event: Event, result: RunResult) -> None:
        raise NotImplementedError

    def stderr_line(self, line: str) -> None:
        raise NotImplementedError

    def notice(self, line: str) -> None:
        raise NotImplementedError

    def finish(self, outcome: RunOutcome) -> None:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


def _is_a_reporter(reporter: JsonReporter) -> Reporter:
    """mypy checks here that `JsonReporter` keeps the reporter protocol."""
    return reporter
