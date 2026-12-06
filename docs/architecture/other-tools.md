# Other tools

`tlaup sany`, `tlaup pcal` and `tlaup repl`: the other entry points of `tla2tools.jar`, run through the same preflight and launcher as TLC and kept thin. Code: `src/tlaup/tools/`, the commands in `src/tlaup/cmd/sany.py`, `pcal.py`, `repl.py`, and the SANY and PlusCal parsers in `tlaup_parse` ([parser](parser.md)).

## The shape

- **One table of entry points**, `tlaup.tools.ENTRY_POINTS`: `tlc2.TLC`, `tla2sany.SANY`, `pcal.trans`, `tlc2.REPL`. Nothing else names a main class. Which build can run which tool is known without starting it, from the capabilities recorded at install (a rolling build has the REPL, v1.7.4 does not); a version string is never compared. When upstream ships an entry point of its own, it becomes one more capability and the table prefers it; the commands do not change.
- **The same preflight as `tlc`**, in the same order: the command line, the spec, the tool build (with the first-run question), whether the build can run the tool, then Java. `--java-opt` and `--auto-install` work as for `tlc`, and so does the encoding the launcher sets.
- **Thin.** These commands add no tool flags beyond `--java-opt` and `--auto-install`, do not reinterpret the tool's result except `sany`'s exit code, look at the tool's arguments only to refuse `sany -d`, write no files, and do not retry.

## sany

- **Runs in the spec's folder**, unlike `tlc`, with the bare file name. SANY looks for the modules a spec extends in its working folder, not beside the spec; putting the spec's folder on `-DTLA-Library` instead would rank it below the starting folder, so a stray module there would win. In the spec's folder `tlaup sany` sees the modules `tlaup tlc` sees, since TLC searches the spec's folder first. The folder is the one the user named, links not resolved.
- **The same classpath and `-DTLA-Library` as a TLC run of that spec**, so registered modules, a project's `modules/` and jars on the classpath are found by both alike.
- **Both streams through one pipe**, in the order SANY wrote them, into one `SanyParser`; v1.7.4 writes one line of a missing-module error to stderr, which would otherwise be lost or reordered. Each line is routed by the class the parser gave it; nothing in tlaup matches SANY's text.
- **Each diagnostic once, on stdout, in the editor form** `path:line:col: severity: message`, the lines of a message joined with `; `, so editors and scripts can jump to it. The path is the file SANY announced for the module, relative to where tlaup was started when it is below it; a diagnostic with no location has no `:line:col`. Under each diagnostic with a location come the two lines before, the line with carets under the columns, the position in words and the two lines after, as 0.8 showed them. SANY's banner and progress go to stderr, and a last line there counts errors and warnings.
- **Exit code**: 150 when any diagnostic is an error, else SANY's own. A semantic error leaves SANY itself exiting 0, and a spec `tlaup tlc` refuses must not pass `tlaup sany`; which diagnostics are errors is the parser's rule, the same inside and outside a TLC run.
- **`-d` is refused**: with no input SANY's explorer waits for ever. Only that exact argument is looked at; SANY refuses grouped flags itself.

## pcal

- **Runs in the spec's folder** too, so the two tools that read a spec on their own have one rule, `-writeAST` writes `AST.tla` beside the spec, and the file names in messages stay short. The translator writes the new `.tla`, `.old` and `.cfg` beside the spec wherever it is started.
- **Only the tools jar on the classpath**: the translator reads no modules.
- **Both streams through one pipe into a `PcalParser`.** Each error is printed on stdout in the editor form with the spec's path; each label the translator added (`-label` with `-reportLabels`) is printed on stdout as `path:line:col: label NAME added`, one per line in the translator's order; every line the parser does not recognise is printed as written, and nothing is lost. A note on stderr says which files the translator wrote.
- **Exit code**: the translator's own, unchanged.

## repl

- **A passthrough run**: the REPL is interactive and has its own line editor, so its streams are the terminal's. It runs in the folder tlaup was started from, with the classpath and `-DTLA-Library` of a TLC run without a spec (registered modules and the config paths).
- **Ctrl-C is the REPL's**: tlaup leaves SIGINT to the child, which shares the terminal's process group; SIGTERM and SIGHUP from outside are forwarded, and the lifeline ends the JVM if tlaup is killed.
- **A build without the REPL** (v1.7.4) is refused with code 3 and the hint to install a rolling build, before Java is started.
- **Exit code**: the REPL's own.

## Considered and rejected

- **`sany` in the folder tlaup was started from, as `tlc`**: SANY would not find a spec's own modules. **SANY's `-error-codes`** on builds that have it: two behaviours to test, and a parse error is 255 either way. **SANY's XML exporter**: gives errors as the same text, and fails on v1.7.4 with Java 25. **Several specs per call**: a shell loop does it. **Reading stdout only**: drops v1.7.4's stderr line. **Passing `-d` through**: hangs until killed.
- **Passing the translator's output straight through**: there would be nothing to test against captured output, and no editor form for an editor to jump to. **Translating a copy and comparing**: logic upstream does not have. **`-nocfg` by default** to protect a hand-written cfg: changes the translator for everyone, and a first translation would then write no cfg.
- **Colour or history of tlaup's own in the REPL**: it is interactive with its own line editor. **Forwarding SIGINT to the REPL as `tlc --raw` does**: a Ctrl-C meant to cancel a line would end it.
- **Comparing version strings to decide what a build can do**: rolling builds have no version to compare; a class in the jar is the fact.

## Tests that prove it

- `tests/unit/tools/test_entry_points.py`: each main class of the table exists in the jars that should have it.
- `tests/unit/tools/test_invocation.py`: the preflight's order, the working folder, the classpath of each tool, the `-d` refusal.
- `tests/unit/tools/test_sany.py`, `test_pcal.py`, `test_repl.py`: the exit code rule, the routing of each line, the REPL's passthrough.
- `tests/features/sany.feature`, `pcal.feature`, `repl.feature`: the commands end to end with the fake `java` replaying the golden captures.
- `tests/parse/test_sany.py`, `test_pcal.py`: the parsers on the real captures.
- `tests/integration/test_tools.py`: the three tools on real jars, a module shadowed in the starting folder, the excerpt, and the REPL as a real process.
- `tests/lifeline/test_repl_terminal.py`: the REPL on a pseudo-terminal with the lifeline.
