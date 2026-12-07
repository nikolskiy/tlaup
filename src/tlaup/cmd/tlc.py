"""`tlaup tlc SPEC [options] [-- TLC ARGS...]` (floor plan: docs/architecture/runner.md).

The command parses its options, builds the request, calls the preflight, the command builder and one of the two
run functions, prints the preflight's warnings and the run's notes, and exits with the run's code. It does not
enter the run folder, parse, or decide the exit code. Nothing heavy is imported at the top.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

import typer

from tlaup.cmd.common import SPEC_HELP
from tlaup.cmd.completion import complete_spec

if TYPE_CHECKING:
    from collections.abc import Callable

    from tlaup.context import AppContext
    from tlaup.errors import TlaupError
    from tlaup.tlc.invocation import TlcInvocation, TlcRequest
    from tlaup.tlc.runner import RunOutcome
    from tlaup.ui import Ui
    from tlaup.versioning.store import Build

HELP = "Run the TLC model checker on a TLA+ specification."
TLC_ARGS_HELP = (
    "TLC's own arguments, after `--`: tlaup tlc Spec -- -deadlock. Relative paths after `--` are read from the "
    "folder you run tlaup in, -config from the spec's folder; absolute paths are advised."
)
CFG_HELP = "The model's .cfg file, a name or a path (default: TLC's own, Spec.cfg beside the spec)."
WORKERS_HELP = "The number of TLC workers, or auto for one per core (default: the setting tlc.workers)."
COVERAGE_HELP = "Report how often each action and expression was evaluated."
RAW_HELP = (
    "Print TLC's own output unchanged, with no parsing or formatting. "
    "On Windows a closed output pipe does not stop TLC."
)
KEEP_HELP = "Keep the run folder when the run is interrupted or crashes after a complete checkpoint."
SHOW_COMMAND_HELP = (
    "Print the command that would run, and run nothing. The printed command does not stop TLC when the terminal "
    "that pasted it is killed; for a long run pasted by hand, replace the -metadir value with a folder of your own."
)
JAVA_OPT_HELP = "An option for the JVM, repeatable: --java-opt=-Xmx8g."
PLAIN_HELP = (
    "Plain output on a terminal too: each line as it arrives, no live view (default: the setting tlc.plain). "
    "No effect with --raw."
)
REFRESH_INTERVAL_HELP = (
    "How often the live view is redrawn, in seconds (default: the setting tlc.refresh_interval, 1.0). "
    "No effect with plain output or --raw."
)
REFRESH_SETTING = "tlc.refresh_interval"
REFRESH_VARIABLE = "TLAUP_TLC_REFRESH_INTERVAL"
REFRESH_MIN, REFRESH_MAX = 0.1, 60.0
JSON_HELP = (
    "Write the result as one JSON document on stdout when the run ends; progress and the spec's own output go to "
    "stderr. Not with --raw or --show-command."
)
AUTO_INSTALL_HELP = "With no tools installed, install this build without asking: stable or rolling."


def tlc(  # noqa: PLR0913, PLR0917 - a command with thirteen options takes them as parameters
    ctx: typer.Context,
    spec: str = typer.Argument(..., metavar="SPEC", help=SPEC_HELP, show_default=False, autocompletion=complete_spec),
    tlc_args: Annotated[
        list[str] | None, typer.Argument(metavar="-- TLC ARGS", help=TLC_ARGS_HELP, show_default=False)
    ] = None,
    cfg: str | None = typer.Option(None, "--cfg", metavar="FILE", help=CFG_HELP, show_default=False),
    workers: str | None = typer.Option(None, "--workers", metavar="N|auto", help=WORKERS_HELP, show_default=False),
    coverage: bool = typer.Option(False, "--coverage", help=COVERAGE_HELP),
    raw: bool = typer.Option(False, "--raw", help=RAW_HELP),
    plain: bool = typer.Option(False, "--plain", help=PLAIN_HELP),
    refresh_interval: float | None = typer.Option(
        None,
        "--refresh-interval",
        metavar="SECONDS",
        min=REFRESH_MIN,
        max=REFRESH_MAX,
        help=REFRESH_INTERVAL_HELP,
        show_default=False,
    ),
    keep: bool = typer.Option(False, "--keep", help=KEEP_HELP),
    show_command: bool = typer.Option(False, "--show-command", help=SHOW_COMMAND_HELP),
    java_opt: Annotated[
        list[str] | None, typer.Option("--java-opt", metavar="OPT", help=JAVA_OPT_HELP, show_default=False)
    ] = None,
    auto_install: str | None = typer.Option(
        None, "--auto-install", metavar="stable|rolling", help=AUTO_INSTALL_HELP, show_default=False
    ),
    json_output: bool = typer.Option(False, "--json", help=JSON_HELP),
) -> None:
    """Run the TLC model checker on a TLA+ specification."""
    import random
    import sys
    from dataclasses import replace
    from pathlib import Path

    from tlaup.cmd.common import run_build
    from tlaup.cmd.tool._shared import utc_now
    from tlaup.errors import TlaupError, UsageError
    from tlaup.reporters import ReporterOptions, make_reporter
    from tlaup.tlc.command import build_tlc_command
    from tlaup.tlc.invocation import TlcRequest, check_command_line, resolve_tlc_invocation
    from tlaup.tlc.runner import run_tlc, run_tlc_raw
    from tlaup.versioning.first_run import read_auto_install

    app: AppContext = ctx.find_root().obj
    ui = app.ui
    auto = read_auto_install(auto_install, app.env)  # a usage error, before the preflight
    request = TlcRequest(
        spec=spec,
        cfg=cfg,
        workers=workers,
        coverage=coverage,
        raw=raw,
        json=json_output,
        show_command=show_command,
        keep=True if keep else None,
        java_opts=tuple(java_opt or ()),
        extra_args=tuple(tlc_args or ()),
    )
    check_command_line(request, app.env)  # Step 0 of the preflight: reads nothing from the disk, so no settings yet
    # With --json, a tlaup error from here on still writes a document: the spec was not checked, and why.
    builds: list[Build] = []
    inv: TlcInvocation | None = None
    reporter = None
    try:
        # The first read of the settings. The interval only paces the layout, which --json never draws.
        interval = 1.0 if json_output else read_refresh_interval(refresh_interval, app)
        inv = resolve_tlc_invocation(
            request,
            paths=app.paths,
            settings=app.settings,
            env=app.env,
            cwd=Path.cwd(),
            home=Path.home(),
            get_build=_recorded(_pinned_build(app) if show_command else run_build(app, auto), builds),
            now=utc_now,
            rng=random.SystemRandom(),
        )
        java_inv = build_tlc_command(inv)
        if show_command:
            argv = replace(java_inv, lifeline=False).argv()  # the printed command leaves out the lifeline agent
            line = _join(argv, windows=sys.platform == "win32")
            ui.out.print(line, markup=False, highlight=False, emoji=False, soft_wrap=True)
            return  # never wrapped or read as markup; exit 0
        for text in inv.warnings:
            ui.warning(text)
        if request.raw:
            outcome = run_tlc_raw(inv, java_inv, paths=app.paths, now=utc_now, notice=ui.note)
        else:
            reporter = make_reporter(app, ReporterOptions(plain=plain, refresh_interval=interval, json=json_output))
            outcome = run_tlc(inv, java_inv, reporter, paths=app.paths, now=utc_now, notice=ui.note)
    except TlaupError as error:
        if json_output and not isinstance(error, UsageError) and not getattr(reporter, "wrote_document", False):
            _write_not_checked(app, request, inv, builds, error)
        raise
    print_run_notes(outcome, ui)
    raise typer.Exit(outcome.exit_code)


def read_refresh_interval(option: float | None, app: AppContext) -> float:
    """The option, else the setting ``tlc.refresh_interval``; from 0.1 to 60 seconds, else UsageError.

    The schema checks only that the setting is a number; the range is the command's, so a value
    from the environment or the config file is a usage error too, naming where it came from. Typer checks the
    option's range itself, so the option is checked here again only as a guard.
    """
    from tlaup.config.loader import EDIT_HINT
    from tlaup.errors import UsageError

    if option is not None:
        source, value, hint = "the option --refresh-interval", option, None
    elif REFRESH_VARIABLE in app.env:  # the environment layer wins over the file
        source, value, hint = f"the environment variable {REFRESH_VARIABLE}", app.settings.tlc.refresh_interval, None
    else:
        source, value = f"config.yaml: {REFRESH_SETTING}", app.settings.tlc.refresh_interval
        hint = EDIT_HINT
    if not REFRESH_MIN <= value <= REFRESH_MAX:  # false for nan too
        message = f"{source} must be from {REFRESH_MIN:g} to {REFRESH_MAX:g} seconds, not {value:g}"
        raise UsageError(message, hint=hint)
    return value


def _join(argv: list[str], *, windows: bool) -> str:
    """One line a shell reads back as ``argv``."""
    if windows:
        import subprocess

        return subprocess.list2cmdline(argv)
    import shlex

    return shlex.join(argv)


def _pinned_build(app: AppContext) -> Callable[[], Build]:
    """``get_build`` for ``--show-command``: the pin or an error; never asks, installs or sends a request.

    The same errors as ``ensure_tools(..., may_install=False)``, with no GitHub client built."""

    def get_build() -> Build:
        from tlaup.cmd.tool._shared import open_store, pinned_build

        return pinned_build(open_store(app))

    return get_build


def _recorded(get_build: Callable[[], Build], builds: list[Build]) -> Callable[[], Build]:
    """``get_build`` that keeps the build it found, for a document written when a later step fails."""

    def get_build_and_keep() -> Build:
        build = get_build()
        builds.append(build)
        return build

    return get_build_and_keep


def _write_not_checked(
    app: AppContext, request: TlcRequest, inv: TlcInvocation | None, builds: list[Build], error: TlaupError
) -> None:
    """The document of a run tlaup stopped before TLC started, as far as the preflight got."""
    import contextlib
    from pathlib import Path

    from tlaup.errors import TlaupError
    from tlaup.project.spec import resolve_spec
    from tlaup.reporters.document import JavaDoc, RunBuildDoc, not_checked_document, write_document
    from tlaup.reporters.text import format_path
    from tlaup.versioning.spec import format_build

    cwd = Path.cwd()
    spec, cfg = request.spec, request.cfg  # as typed, unless the preflight found them
    java: JavaDoc | None = None
    if inv is not None:
        spec = format_path(inv.spec, cwd)
        cfg = None if inv.cfg is None else format_path(inv.cfg, cwd)
        java = {"version": inv.java.version}
    else:
        with contextlib.suppress(TlaupError):  # a lookup only, as the preflight made it
            spec = format_path(resolve_spec(request.spec, cwd), cwd)
    build: RunBuildDoc | None = None
    if builds:
        found = builds[-1]
        build = {
            "name": found.name,
            "build": format_build(found),
            "commit": found.commit,
            "calver": found.calver,
            "tlc_version": None,
        }
    document = not_checked_document(spec, cfg, build, java, error)
    if inv is not None:
        document["warnings"] = list(inv.warnings)  # the preflight finished; its warnings were printed too
    write_document(app.ui.out.file, document)


def print_run_notes(outcome: RunOutcome, ui: Ui) -> None:
    """What a run that returned leaves to say, on stderr.

    The kept folder's two lines; or, for a raw run, the checkpoint that was not kept; then, for a parsed run whose
    TLC exit code and verdict disagree, one warning naming both.
    """
    from tlaup.reporters.text import DROPPED_CHECKPOINT
    from tlaup.tlc.rundirs import kept_note

    if outcome.kept is not None:
        for line in kept_note(outcome.kept):
            ui.note(line)
    elif outcome.result is None and outcome.dropped_checkpoint in DROPPED_CHECKPOINT:
        ui.note(DROPPED_CHECKPOINT[outcome.dropped_checkpoint])  # a parsed run's result line already says it
    warning = disagreement(outcome)
    if warning is not None:
        ui.warning(warning)


def disagreement(outcome: RunOutcome) -> str | None:
    """The warning when TLC's exit code and the verdict of its output disagree; None when they agree."""
    from tlaup_parse import Verdict

    result, code = outcome.result, outcome.tool_exit_code
    if result is None or code is None or outcome.stopped_by is not None or outcome.stopped_for_closed_pipe:
        return None
    verdict = result.verdict
    if code == 0 and verdict is Verdict.ERRORS:
        count = len(result.errors)
        return f"TLC exited with 0, but its output reports {count} error{'' if count == 1 else 's'}"
    if code == 0 and verdict is Verdict.NOT_CHECKED:
        return "TLC exited with 0, but its output reports that the spec was not checked"
    if code == 0 and verdict is Verdict.INCOMPLETE:
        return "TLC exited with 0, but its output reports an incomplete run"
    if code != 0 and verdict in (Verdict.NO_ERROR, Verdict.NO_ERROR_BOUNDED):
        return f"TLC exited with {code}, but its output reports no error"
    return None
