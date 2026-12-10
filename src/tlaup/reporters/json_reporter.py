"""The reporter of ``tlaup tlc --json``: plain progress on stderr while TLC runs, one document on stdout at the end.

It holds no result of its own: the document is built at ``finish`` from the run and its outcome. It writes to the
plain streams it is given and never loads Rich.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tlaup.reporters.document import run_document, write_document
from tlaup.reporters.text import progress_line
from tlaup_parse import OutputLine, ProgressMade

if TYPE_CHECKING:
    from typing import IO

    from tlaup.reporters.base import Reporter, RunInfo
    from tlaup.tlc.runner import RunOutcome
    from tlaup_parse import Event, RunResult


class JsonReporter:
    """Writes progress, the spec's own output, TLC's stderr and tlaup's notices to stderr as they come, and the
    document to stdout at ``finish``."""

    write_error: OSError | None

    def __init__(self, stdout: IO[str], stderr: IO[str]) -> None:
        self._stdout = stdout
        self._stderr = stderr
        self._run: RunInfo | None = None
        self.write_error = None
        self.wrote_document = False  # so a tlaup error after the run does not write a second one

    def start(self, run: RunInfo) -> None:
        self._run = run

    def handle(self, event: Event, result: RunResult) -> None:  # noqa: ARG002 - the document reads the result at the end
        if isinstance(event, ProgressMade):
            self._line(progress_line(event.progress))
        elif isinstance(event, OutputLine):
            self._line(event.line)  # the spec's own output: stdout holds the document alone

    def stderr_line(self, line: str) -> None:
        self._line(line)

    def notice(self, line: str) -> None:
        self._line(line)

    def finish(self, outcome: RunOutcome) -> None:
        if self._run is None or outcome.result is None:
            return
        self.wrote_document = True
        write_document(self._stdout, run_document(self._run, outcome))

    def close(self) -> None:
        if self.write_error is None:
            try:
                self._stderr.flush()
            except OSError as error:
                self.write_error = error

    def _line(self, line: str) -> None:
        """A line on stderr. A failed write is kept for `close` and stderr is left alone after it, so the run goes on
        to write its document on stdout; the runner raises the error after that."""
        if self.write_error is not None:
            return
        try:
            self._stderr.write(line + "\n")
            self._stderr.flush()
        except OSError as error:
            self.write_error = error


def _is_a_reporter(reporter: JsonReporter) -> Reporter:
    """mypy checks here that `JsonReporter` keeps the reporter protocol."""
    return reporter
