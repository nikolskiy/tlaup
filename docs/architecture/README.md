# Architecture

Floor plans of what is built, one per area. Each gives the shape that is hard to see in the code (which pieces talk to which, the rules that must always hold), what was considered and rejected and why, and which tests prove it. None repeats what the code says; for where each module lives, see the [code map](../contributing/development.md#code-map).

| Floor plan | What it covers | Read it when |
| --- | --- | --- |
| [overview.md](overview.md) | The two packages and how they depend on each other, the layers inside `tlaup`, the run pipeline end to end, and the shared pieces: the application context, the folders, the domain errors and the standard streams. | Before working anywhere in the code, and when you touch `context.py`, `errors.py`, `paths.py` or `stdio.py`. |
| [parser.md](parser.md) | How `tlaup_parse` reads TLC, SANY and PlusCal output: framing, interpretation by severity, traces, SANY's state machine, the verdict, and the rule that no output is lost. | You change anything in `src/tlaup_parse/` or the golden files. |
| [runner.md](runner.md) | How a TLC run is set up and watched: the spec, the cfg and the working folder, TLC's arguments, the launcher with its signals and the lifeline, and the run folders. With [the TLA+ specs](../../specs/README.md) of the parts where processes race. | You change `src/tlaup/tlc/`, `src/tlaup/project/`, the launcher, the lifeline, or the specs and their stateful tests. |
| [tools-store.md](tools-store.md) | The store of `tla2tools.jar` builds, identity read from the jar, the lock and the renames, the GitHub client and its rules, verifying a download, and what install, upgrade, uninstall, pin and the first run decide. | You change `src/tlaup/versioning/`, a `tool` command, or the GitHub recordings. |
| [modules-and-java.md](modules-and-java.md) | How a module is checked, compiled and registered, the classpath of a run and its order, finding Java, the JVM options, and the one Java start per run. | You change `src/tlaup/modules/`, `classpath.py`, `locate.py` or `opts.py`. |
| [configuration-and-commands.md](configuration-and-commands.md) | The command tree, how a command is written (thin, lazy imports, messages through `ui`), how settings are layered, loaded and written, completion, and `doctor`. | You add or change a command, a setting, completion or `doctor`. |
| [other-tools.md](other-tools.md) | `sany`, `pcal` and `repl`: the one table of entry points, the shared preflight, why `sany` and `pcal` run in the spec's folder, the editor form and the exit codes, and the REPL's passthrough. | You change `src/tlaup/tools/` or one of these three commands. |
| [reporters.md](reporters.md) | The reporter interface and its order of calls, the one renderer of the result text, plain output and the live layout, the spools, and the cost per line. | You change `src/tlaup/reporters/`, `ui.py`, or how a run's output looks. |
| [testing.md](testing.md) | The two boundaries and three edges, isolation, golden files, the fakes, the step vocabulary and when a scenario needs a real process, expected files, coverage, and the ten rules for writing tests. | You write or change a test, a fake, a step or a golden file. |

Still to come: CI and release.
