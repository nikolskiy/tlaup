# Overview

How the code fits together, and the rules that hold across all of it. The other floor plans go into one area each; this one is the map they hang on. Where each module lives is in the [code map](../contributing/development.md#code-map).

## Two packages in one wheel

The wheel ships two import packages:

- `tlaup_parse` reads the output of TLC, SANY and the PlusCal translator and turns it into events and a result. It uses the standard library only, imports nothing from `tlaup`, and does no file, network, clock or environment access: it is given lines and gives back values. It also holds what each TLC exit code means, since that is a fact about TLC, not about tlaup.
- `tlaup` is everything else: the command line, the tools store, Java, modules, the run, and the display.

The dependency goes one way, from `tlaup` to `tlaup_parse`. That keeps the parser testable from captured output alone, with no Java and no tlaup set-up, and keeps it separable: it could become its own project without untangling anything.

## Layers inside `tlaup`

```text
cli.py           the root group: builds the context, maps every error to one message and one exit code
  |
cmd/             one thin module per command: reads the context, calls domain code, prints through ui
  |
domain           versioning/, tools/, tlc/, java/, modules/, project/, config/, doctor.py
  |              take paths and settings as arguments; return values or raise a tlaup error
  |
reporters/       show a run's events; used by the run commands
shared           errors.py, paths.py, context.py, stdio.py, ui.py, durations.py
```

Each layer may use the ones below it, never the ones above. Nothing outside `cli.py` and `cmd/` imports a command module, and domain code never reaches for the context: it is handed what it needs. That keeps every domain function callable from a test with a temporary folder and a plain settings object.

## The run pipeline

One path serves every tool in the jar. TLC uses all of it; `sany`, `pcal` and `repl` use parts.

```text
command line
  -> request              what the user typed, nothing looked up
  -> preflight            1. the command line alone (conflicting options, values out of range)
                          2. the spec, then the project folder found from it
                          3. the cfg, only if one was named
                          4. the tool build (the first-run question or an install can happen here, and nowhere earlier)
                          5. Java
  -> invocation           frozen; nothing has been created or started
  -> Java command         a pure function of the invocation
  -> --show-command       prints the command and stops: no folder, no question, no install
     or a run            run folder and its lock, signal handlers, then the launcher:
       --raw               the child inherits tlaup's streams; its exit code is tlaup's
       parsed (default)    stdout lines -> parser -> events -> reporter; stderr lines straight to tlaup's stderr
  -> outcome              the result and how the process ended -> the exit code
```

The order of the preflight puts what the user typed before the state of the machine. So a mistyped spec name or two conflicting options are reported at once, even on a machine with nothing installed, and never after a download or a question. The invocation is decided once and then only read: the command `--show-command` prints is the command that runs. The main class of each tool is in one table, `tlaup.tools.ENTRY_POINTS`.

## The shared pieces

**The application context** (`context.py`) holds the folders, the environment, the debug switch and the two consoles. The root callback builds it once per run of the app from the environment and the root options, and commands read it from there. Settings are loaded the first time a command asks for them, not at start, so `--help` and commands that read no setting never import the settings schema or YAML; each config warning is printed once, at that first load. It is the only process-wide cache. Shell completion runs before the root callback, so it reads the folders from the environment itself.

**The folders** (`paths.py`) are the only code that asks the platform or the environment where tlaup keeps files. There are three roots, config, cache and data, from the platform's user folders. `TLAUP_HOME` moves all three at once, which is how the tests and CI keep away from real folders; `TLAUP_CONFIG_DIR`, `TLAUP_CACHE_DIR` and `TLAUP_DATA_DIR` move one each and win over `TLAUP_HOME`. A relative path in any of them is refused rather than read against whatever the current folder happens to be. Everything else (installed builds, the pin, modules, run folders, cached GitHub lookups, the remembered Java check) is a fixed name under those roots.

**The errors** (`errors.py`) come in four families, one per exit code: usage error (2), not set up (3), not found (4), failed (5). The class attribute is the whole mapping from error to code. Named subclasses exist only where a caller or a test must tell two errors apart. Each error carries a one-line message, an optional one-line hint naming the next command, and optional longer details. Domain code raises them; the root group turns each into one `error:` line, and turns anything unexpected into an internal error with code 5 and a pointer to `--debug`. The mapping lives inside the app, not around it, so the in-process test runner sees exactly the codes a real process returns.

**The streams** (`stdio.py`) answer questions about stdout and stderr: is this a pipe, is it the null device, has the reader gone, did a write fail for want of space. It uses the standard library only, because the launcher polls it while a run is going and must not pull in the command-line libraries. With it the root group makes a closed output pipe exit 141 whoever was printing (tlaup's consoles, Typer's help, an error message), a full disk exit 5, and Ctrl-C exit 130, never a traceback and never the 1 a library would otherwise return. On Windows a closed pipe shows up as an invalid-argument error with no file name while a standard stream is a pipe, and only there is that error read as a closed pipe.

## Rules that always hold

`lint-imports` checks the first rule below and the layers above against the source, from the contracts in `.importlinter`, as a step of `uv run poe lint` and a pre-commit hook. Three imports that point up a layer predate the contract and are listed there to be moved down, not copied.

- `tlaup_parse` imports nothing from `tlaup` or from a third-party library, and does no I/O.
- Only `ui.py`, the reporters and the commands print. Domain code returns values or raises a tlaup error.
- tlaup never exits 1 itself. A 1 always comes from Java or the wrapped tool, so a script can tell the two apart. A wrapped tool's own exit code passes through unchanged.
- Every error the user can cause is a tlaup error with one of the four codes; a traceback is printed only with `--debug`.
- Every subprocess is started from an argument list, never through a shell. Every HTTP request has a timeout.
- No module imports `click` or a private part of Typer, except the completion module, which has to speak Typer's completion protocol.
- Importing the command line loads no heavy library (the HTTP client, YAML, the settings schema, Rich's progress and live display); each command imports what it needs when it runs.

## Considered and rejected

- **The parser inside `tlaup`.** It would be free to read files and settings, and could not be tested or reused apart from the rest.
- **One exception class carrying a code**, or an enum of error kinds: tests and callers would compare numbers. **A class per message**: about sixty classes for no gain.
- **A separate exit code for internal errors**: one more number to keep stable for something a script cannot act on. **Using 1 for tlaup's failures**: it clashes with TLC's own 1.
- **Catching errors in `main()` around the app**: it did not work on the Typer tlaup uses, and the in-process test runner would not have seen the codes a real process returns. The root group instead wraps both the parsing of the root options and the running of the command.
- **Loading settings when the context is built**: every command, `--help` included, would pay for YAML and the schema, and a broken config file would stop commands that never read it.
- **Resolving the spec and loading the config wherever needed**: the old code did this up to five times per run, and built the TLC command in one place and edited it in another, so `--show-command` printed a different command from the one that ran.
- **Checking the tool build first**: a mistyped spec name would then be reported only after a first-run question or a download.

## Tests that prove it

- `.importlinter`, run by `lint-imports`: the parser imports nothing of `tlaup` or a third-party library, the JSON result loads no Rich, and the layers hold.
- `tests/parse/test_import_isolation.py`: the parser imports with `tlaup` and the heavy libraries refused, and loads nothing outside the standard library.
- `tests/unit/test_errors.py`: every error class has its family's code, and the families are exactly the table.
- `tests/unit/test_no_own_exit_1.py`: no exit with a literal 1 anywhere in either package's source, and every exit with a computed code is one that is known and counted.
- `tests/unit/test_no_private_imports.py`: no `click`, no private Typer module, outside completion.
- `tests/unit/test_startup.py`: what a fresh interpreter loads for `import tlaup.cli` and for a command that needs no settings.
- `tests/unit/test_context.py`, `tests/unit/test_paths.py`, `tests/test_isolation.py`: the context is built once per run and a failed build leaves nothing behind; the folder variables and their order; every folder is under the test's temporary home.
- `tests/unit/test_stdio.py`, and `tests/unit/test_main_process.py` with `tests/unit/handler_apps.py`: the stream helpers, then real processes with closed pipes, the null device, a full disk and Ctrl-C.
- `tests/features/errors.feature`: one scenario per kind of error, each with its code, one `error:` line and an empty stdout.
- `tests/features/tlc_errors.feature` and `tests/features/tlc_show_command.feature`: the preflight order, and a printed command that is the one that runs, with nothing created or asked.
