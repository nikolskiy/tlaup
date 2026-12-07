# Reporters

How a parsed TLC run is shown: the reporter interface, the one renderer of the result text, the plain output and the live layout, the JSON result, and what keeps them fast. Code: `src/tlaup/reporters/`, with `src/tlaup/ui.py` (the two consoles) and `src/tlaup/durations.py`.

## The interface

A run gives its reporter, in this order: `start(run)` once, just before the child starts (so a run that fails its preflight never opens the layout); `handle(event, result)` for each parser event, `stderr_line` for each line of TLC's stderr, and `notice` for a line of tlaup's own during the run (the waiting line of a signal held during a checkpoint); `finish(outcome)` once, however the run ended; and `close()` from a `finally`. `close` is idempotent, safe before `start` and after a `start` that failed half way, and when `finish` was never reached it still leaves the layout and writes out what was shown, so nothing is lost and the terminal is usable.

- **A reporter never parses.** It receives typed events and the result so far; anything it needs that the result lacks is added to the parser's model.
- **A reporter never decides the exit code** and never raises for a failed run.
- **TLC's stderr and tlaup's notices go through the reporter**, because a reporter that owns the terminal must decide where each line appears; nothing else writes to the terminal during a run.
- **A reporter prints only through the `Ui` it is given.** The terminal reporter prints through its two consoles; the JSON reporter writes to the plain streams under them, which `make_reporter` hands it, so its document is written as it is and it loads no Rich. Either way a closed pipe comes back as an error the application answers with 141; a console or stream of the reporter's own would exit 1.
- **The run folder is not the reporter's business**: whether a folder was kept and how to resume are printed by the command after the reporter is closed.

`TerminalReporter` serves every `tlaup tlc` run without `--raw` or `--json`; `JsonReporter` serves `--json`; `CollectingReporter` keeps everything in lists and prints nothing, for tests and the Python API. The run info a reporter is given carries the build's printed form, so no reporter needs the versioning code.

## The result text

One function, `render_event(event, result)`, gives the lines an event adds to the result text; plain mode writes them to stdout at once, and the layout writes them to a spool copied to stdout when it closes. So a run's result text is the same on a terminal, in a pipe and in a file.

- **The header** (stderr): the build as the store knows it, Java's version, the workers, then the spec and cfg. A part that is not known is left out, with no placeholder. TLC's own version line is shown only when it differs from the store's.
- **The spec's output and anything unrecognised** go to stdout exactly as TLC printed them, at once. An unknown message is prefixed `TLC message <code>:` so it can be reported.
- **Errors, in arrival order.** `Error:` and the message as TLC printed it (a nested message's lines in place), then everything that belongs to the error as it arrives: related messages and trace states, indented under it. The message is never skipped because a trace exists. When TLC's line already starts with `Error:` or `Warning:`, tlaup's prefix is left off.
- **Traces**: every state, numbered as TLC numbered it, printed when it arrives, with the action and `File.tla:line:col`, each variable on its own line, and `*` on a variable whose value changed from the state before (the changed part highlighted on a colour terminal). Values are printed as TLC wrapped them.
- **Diagnostics** of SANY in the editor form with the source excerpt under them, made by the same functions as `tlaup sany` (`text.py`, which imports nothing of the reporter).
- **Progress** (stderr, plain mode): one line per TLC progress message, numbers with thousands separators; nothing is held back or rate-limited, because TLC spaces them itself and a clock-dependent line would make expected output depend on timing.
- **After the run**: the final counts (marked "about" when a resumed run's counts cannot be exact), the coverage table and the spec's source with counts when `--coverage` was given, then the result line: the verdict in words, beside it TLC's exit code and its meaning, and the duration. When the verdict and the exit code disagree, both are shown and a warning says so.
- **The override hint**: after an exception early in the run, when the run has override classes, a `hint:` on stderr names the likely cause, including an override class too new for the running Java.
- **Text from outside tlaup is never markup.** TLA+ records use square brackets, Rich's tag syntax; every such line is built as a Rich `Text` from a plain string, with highlighting off.
- Nothing in the result text is wrapped or cut by tlaup; only the layout's panels cut lines to fit.

## The JSON result

`tlaup tlc --json` writes one JSON document on stdout when the run ends, however it ends: tlaup's reading of the run, built from the same result the text is, not TLC's messages. `tool list`, `tool path` and `module list` take `--json` too. The shapes are `TypedDict`s in `document.py`, which also builds and writes the documents; `docs/reference/json-result.schema.json` is generated from them with pydantic, and a test fails when it drifts. The docstrings under the fields and classes become the schema's descriptions; pydantic's titles, which only repeat the names, are dropped, and the definitions lose the classes' `Doc` suffix.

- **The schema only grows within a version.** Every document starts with `schema`, a number; within it a field may be added, never removed or renamed. Every key is always present, `null` when it is not known. A list is always an object with the schema at the top, never a bare array.
- **The exit code stays TLC's.** The document carries TLC's code beside the verdict (the parser's five words) and the signal that stopped the run, so a script reads both without parsing text.
- **One document at the end, never a stream.** While TLC runs the JSON reporter writes progress, the spec's own output, TLC's stderr and tlaup's notices to stderr as plain lines; the layout is never drawn. An interrupted run still writes its document, with the counts of the last progress report when TLC printed no final ones. A write to stderr that fails is kept, not raised, so the document still reaches stdout; the runner raises it afterwards. The document is ASCII, other characters escaped, since stdout has the locale's encoding.
- **A run tlaup stops before TLC starts** writes a document too, verdict `not-checked`, with tlaup's error and as much of the build and Java as the preflight found; the `tlc` command writes it, since no reporter has started. A usage error stays a plain message with nothing on stdout, and `--json` with `--raw` or `--show-command` is one, since a raw run parses nothing and the printed command is not a document. The refresh interval is not read with `--json`, so a bad one cannot stop it.
- **Values are TLC's text, on one line**: a value TLC wrapped is folded by `tlaup_parse.one_line`, with string literals left alone; the parsed value tree is not published. An error's `message` is TLC's opening message and its `details` the later ones, without the lines that only introduce the trace. TLC's times keep its local time, written with a `T` and no zone, since TLC prints none; the seed is a string, being 64-bit; paths are relative to the current folder when below it, as in the editor form.
- **The JSON path loads no Rich.** `document.py` and `json_reporter.py` use only the plain helpers of `text.py` (counts, paths, the progress line); `AsPrinted` lives in `ui.py` and the value diff in the terminal reporter. The import contracts in `.importlinter` keep it so.

## The live layout

On a terminal, when both stdout and stderr are terminals, `TERM` is not `dumb`, the terminal is at least 60 by 15, and plain output was not asked for (`--plain`, `tlc.plain`), the reporter shows a full-screen layout on stderr in the alternate screen: Header, Status (phase, elapsed time, counts, the key hint, or the waiting line), State space progress, and Output (the newest result lines and TLC's stderr lines marked `stderr:`). A Rich `Live` redraws it from its own thread at the refresh interval (`--refresh-interval`, `tlc.refresh_interval`, one second by default) from a view the reporter replaces on each event, so the elapsed time ticks while TLC is silent. When the layout closes, the spools are copied out: TLC's stderr and tlaup's lines to stderr, then the result text to stdout, so the scrollback holds what a plain run would have printed. Should tlaup exit without `close`, a handler restores the terminal.

## Cost and memory

Each line is handled once, when it arrives; nothing is re-scanned. The parser keeps the newest 10,000 output lines and counts the rest; plain mode has already printed every line, and the layout's spool keeps at most 1 MiB in memory and the rest in a temporary file. A frame is drawn from a view of the newest 200 lines and 50 progress rows, so drawing costs the same whatever the amount of output.

## Rules that always hold

- The result text is the same in plain mode, after the layout, and in a pipe.
- Nothing TLC printed is dropped or reordered; an error's message comes first, then what belongs to it, in arrival order.
- The layout and progress go to stderr; stdout carries only the result, and with `--json` only the document.
- No reporter parses TLC text, and none prints except through `Ui`.

## Considered and rejected

- **A callback taking the whole result on every line**, as 0.8 had: the reporter has to work out what is new by comparing lengths, a cost that grows with the square of the output. **Generators or async consumers**: nothing here is concurrent. **The launcher writing TLC's stderr directly**: it would draw over the layout.
- **Tree widgets for traces**: box characters and re-indented values fight TLC's own wrapping and read badly when piped. **Printing the trace only at the end**, or the related messages before the states: a long trace would appear late. **A heading with the state count**: the count is not known when the first state arrives. **Hiding progress in plain mode**: a CI log is where it is wanted.
- **Publishing `RunResult.to_dict()` as the JSON result**: it would freeze the parser's bookkeeping and TLC's message framing. **The parsed value tree in traces**: verbose and hard to take back; it can be added as a field. **A JSON Schema written by hand beside the shapes**: two homes for one shape. **Expected documents compared as text**: indentation and key order would become contract.
- **A one-line footer instead of the full-screen layout**: keeps the scrollback during the run, but the full layout was chosen, and the spool gives the scrollback back at the end. **The layout on stdout**: stdout is for the result. **The layout without the alternate screen**: scrolls the scrollback away and leaves half a frame behind on an interrupt. **Printing the result text from the result at the end**: the result keeps only the newest lines and not their order among errors. **Keys to scroll the Output panel**: needs stdin in raw mode, which fights Ctrl-C and piped input.
- **The refresh interval as a minimum gap between progress lines**: lines would depend on the clock in tests, and TLC spaces them anyway. **Changing how often TLC reports**: TLC's setting, passed after `--` by whoever wants it.
- **Raising the cap on kept output so the layout could reprint from it**: unbounded again. **Redrawing on every event**: a whole frame per line.

## Tests that prove it

- `tests/unit/reporters/test_terminal.py`: every golden case of both builds replayed through the real parser into the reporter (`replay.py`), compared with the expected files under `expected/terminal/`, which are reviewed as what a user sees; and the streams, the no-markup rule, the override hint, and the linear cost.
- `tests/unit/reporters/test_layout.py`: the layout's frames as text, the spools, the refresh interval given to `Live`, the cost, and the terminal restored by a process that exits without `close`.
- `tests/unit/reporters/test_make_reporter.py`: when the layout is on.
- `tests/unit/reporters/test_text.py`: the editor form, the excerpt, each form of the result line, the value diff.
- `tests/unit/reporters/test_collecting.py`, `tests/unit/test_ui.py`, `tests/unit/test_durations.py`: the collecting reporter, the consoles, the one duration form.
- `tests/unit/tlc/test_runner.py`: the order of the reporter calls in a real run frame, `finish` after a signal, `close` after a failure.
- `tests/features/tlc_run.feature`, `tlc_live.feature`: the output end to end, and the layout on a pseudo-terminal read through a terminal emulator.
- `tests/features/tlc_json.feature`, `list_json.feature`: the documents compared by value with the files under `expected/tlc_json/` and `expected/list_json/`, which are reviewed as what a script reads; the streams, an interrupted run, a run stopped before TLC, and the usage error.
- `tests/unit/reporters/test_document.py`: the published schema is the one the shapes give. `lint-imports` (`.importlinter`): the JSON path loads neither Rich nor the terminal reporter.
