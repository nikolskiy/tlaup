# Runner

How a `tlaup tlc` run is set up, started, watched and ended: the preflight's rules for the spec, the cfg and TLC's arguments, the Java launcher with its signals and the lifeline, and the run folders. The order of the whole pipeline is in the [overview](overview.md#the-run-pipeline); the parts where several processes race (the run folders, the signals) were specified in TLA+ first, and [specs/README.md](../../specs/README.md) says what was checked and what was found. Code: `src/tlaup/tlc/`, `src/tlaup/project/`, `src/tlaup/java/launcher.py` and the lifeline agent in `src/tlaup/java/lifeline/`.

## The spec, the cfg and the working folder

- **TLC runs where tlaup was started**, with the spec as an absolute path. TLC then takes the spec's folder as its base: modules beside the spec are found, `-DTLA-Library` is honoured, and nothing in the working folder can shadow them. Symbolic links in the spec's path are not resolved, because TLC looks for modules beside the path it is given, and a spec linked into a project must keep the project's modules.
- **The cfg tlaup checked is the cfg TLC reads.** `--cfg` is found as given if absolute, else beside the spec, then in the working folder, then in the project root, and only as a name ending in `.cfg` (TLC strips and re-adds the suffix, so another file could be opened). It is passed to TLC relative to the spec's folder, computed from the resolved forms of both paths (on Windows from the textual forms, since Windows collapses `..` as text). Without `--cfg` tlaup checks nothing: TLC looks for `Spec.cfg` itself, and a rolling build can also take the configuration from inside the spec.
- **Spec names.** `.tla` is appended, never substituted, so `Foo.v2` means `Foo.v2.tla`; then `spec/<name>.tla` is tried. A file that does not end in `.tla` is never taken as the spec (`tlaup tlc Spec.cfg` hints at `Spec.tla`), and the error lists every path tried.
- **The project root** is the spec's folder if it holds `modules/`, `classes/` or `lib/`, or its parent if the spec's folder is named `spec`, `specs`, `test` or `tests` and the parent holds one of them; never the home folder or a filesystem root. It decides which project classes, modules and jars join the run ([modules and Java](modules-and-java.md)). It is deliberately narrow until a project file exists to mark a project.
- **TLC's own arguments go after `--`.** tlaup looks at a short list of them, by exact match, and only to avoid a conflict or to know what it must not add: `-workers`, `-coverage`, `-config` (which conflict with `--workers`, `--coverage`, `--cfg`), and `-metadir`, `-tool`, the trace-spec flags, `-recover`, `-difftrace`, `-fp`, `-seed`. That table in `invocation.py` is the only place such rules live. A flag given both ways is a usage error, not "last one wins", since which one TLC honours was not checked. `--json` with `--raw` or `--show-command` is refused in the same first step: a raw run parses nothing to report, and the printed command is not a document. Relative paths after `--` are TLC's business: `-config` is read against the spec's folder, every other path flag against the working folder.
- **Trace-spec files are off by default.** tlaup passes `-noGenerateSpecTE` on builds that have it, unless a trace-spec flag is among TLC's arguments, so a failed run leaves nothing in the project.
- **Override classes** are collected from each classpath entry's service file, plus the default `tlc2.overrides.TLCOverrides` where an entry holds that class, without duplicates. Most load failures are silent in TLC (the TLA+ definition just runs), so the preflight checks each class (on the classpath, an `ITLCOverrides`, loadable by this build, not shadowed) and warns before the run, and the run goes ahead: the TLA+ definitions may be correct fallbacks.
- **A non-ASCII spec or cfg path under a C or POSIX locale** gets a warning with the fix (`LC_ALL=C.UTF-8`); tlaup does not change the child's environment behind the user's back.

## The launcher

`run_streaming` (a parsed run, `sany`, `pcal`) and `run_passthrough` (`tlc --raw`, `repl`) are loops over the steps of one `ChildRun`, so the stateful test can drive them a step at a time.

- **Streaming.** The child's stdout and stderr are read by two threads into one bounded queue; the main thread takes lines, decodes each as UTF-8 with replacement (TLC writes UTF-8 because the launcher always passes `-Dfile.encoding`, `-Dstdout.encoding` and `-Dstderr.encoding`, so the locale no longer matters), and hands them to the parser and the reporter. Every fifth of a second it also checks whether the reader of tlaup's stdout has gone: with progress on stderr and the result at the end, `tlaup tlc Spec | head` would otherwise run TLC to its end unseen. If a callback raises, the child is stopped, the queue drained for at most two seconds, and the exception goes on, so tlaup never hangs on a blocked reader thread.
- **Passthrough.** The child inherits tlaup's streams; nothing is read, and its exit code is tlaup's.
- **Signals.** `signals_held` installs handlers for SIGINT, SIGTERM and SIGHUP for the whole run, from before the child starts until the summary is printed and the run folder is dealt with, and restores the old ones after. A handler records the signal and, if a child is attached, acts on it; it never raises or prints. The first signal stops the child gracefully (terminate, then kill after ten seconds); a second kills it at once. tlaup exits 130, 143 or 129 for the first signal. A signal ignored when tlaup started stays ignored (so `nohup` works), and tlaup's handlers are Python functions, never "ignore", which a JVM would inherit. SIGQUIT is caught and does nothing, or is forwarded to the JVM of a parsed run, so Ctrl-\ still gives a thread dump.
- **A process group of its own.** On Linux and macOS the JVM of a parsed run starts in its own process group, so the terminal's Ctrl-C reaches tlaup alone, which then decides. In a raw run and the REPL the child shares tlaup's group, as an interactive program should.
- **Checkpoints.** While the parser reports that TLC is writing a checkpoint, a first signal is held and sent on when the checkpoint is written, with a line saying so; a checkpoint cut in the middle may later resume and silently miss states.
- **The lifeline.** Every JVM tlaup starts carries a small Java agent, first among the JVM options, given tlaup's process id. It polls whether tlaup is alive and ends the JVM within about two seconds once it is not, however tlaup ended: SIGKILL and crashes included. Without it the JVM outlives a killed tlaup on every system. `--show-command` prints the command without it.

## Run folders

```text
<cache>/runs/<run-id>.lock     held by tlaup for the whole run, and by its JVM
<cache>/runs/<run-id>/         TLC's -metadir: run.json, then TLC's own timestamped folder
```

- **One folder per run,** parsed or raw, named by the UTC start time and eight random hex digits. No per-spec folder, no matching by name, so one run's cleanup can never touch another spec's state. The lock file sits beside the folder, so the lock is held before the folder exists. On Linux and macOS the JVM inherits a duplicate of the lock's descriptor, so the lock stays held while a JVM of a killed tlaup still runs. The lock is tlaup's own `RunLock`, which looks at the file again once it holds the lock and never unlinks on release.
- **Kept only when asked.** A run keeps its folder only when it asked at the start (`--keep`, `tlc.keep`, `TLAUP_TLC_KEEP`), did not finish, and holds a complete checkpoint (`queue.chkpt` and `vars.chkpt`, no `.tmp` file). A `-dfid` checkpoint is never kept. Otherwise the folder is deleted at the end of the run however it ended, and the summary says when a checkpoint was dropped and why. TLC checkpoints every 30 minutes by itself, so keeping every interrupted run's folder would leave gigabytes behind.
- **The resume command.** tlaup passes `-fp` and `-seed` when the user did not, records them in `run.json`, and repeats them in the printed resume command: a resume that repeats them gives exact counts, others over-count. A resumed run is marked, and its counts are called approximate when they cannot be exact.
- **The sweep** at the start of every run, and `cache clean`, visit each entry under its lock, trying it once: a held lock means a live run, which is left alone. A kept folder is never swept; an unsettled one (its tlaup was killed) goes at once unless it asked to be kept and is resumable; a folder with no `run.json` goes after 30 days; a lock file with no folder goes after an hour. `cache clean` spares a resumable folder unless `--all` is given. Each run prints a reminder of the kept folders and their size.
- **Removing a lock file is the last step under its lock**, so nobody can hold a new file of the same name meanwhile.

## Rules that always hold

- The preflight decides everything once; the Java command is a pure function of the invocation, and `--show-command` prints exactly the command that runs, creating nothing.
- No run folder is deleted while a TLC works in it, and at most one TLC works in a folder (on Linux and macOS; on Windows the seconds before the lifeline acts remain open).
- A signal is never lost: once recorded, tlaup exits, and the child is stopped or already gone.
- The JVM never outlives tlaup by more than about two seconds.
- A run never leaves files in the project folder, and never reads a cfg other than the one tlaup checked.

## Considered and rejected

- **Running TLC in the spec's folder** with the bare name: well tested and independent of where tlaup starts, but the folder the user is in was preferred, so relative paths behave as at a shell. **Keeping the project root as working folder**: kept both path defects unless the spec was absolute anyway.
- **A folder per spec with an exact-name match and a pid file**: collisions within one second on v1.7.4, and pids are reused. **A lock file inside the folder**: a gap between making the folder and locking it.
- **Keeping every folder that holds a checkpoint unless told otherwise**: every run stopped after half an hour would keep gigabytes for weeks. **Asking at Ctrl-C whether to keep**: a new prompt, and nobody can answer in CI, a raw run or after a kill. **An expiry for kept folders**: a kept folder is something the user asked for; the reminder at each run replaces a silent removal. **Keeping an incomplete checkpoint with a warning**: the resume can report "no error" having missed states.
- **Handlers scoped to the process loop**: a quick second Ctrl-C would lose the summary. **Leaving Ctrl-C to the terminal in a raw run**: a SIGINT sent to tlaup alone, as a CI system does, would not reach TLC.
- **Decoding with the locale's encoding**: what TLC writes follows the options the launcher passes, not the locale. **`surrogateescape`**: keeps the bytes but gives strings Rich and JSON cannot print. **Setting `LC_ALL=C.UTF-8` for the child**: changes its environment behind the user's back, and `C.UTF-8` is missing on some systems.
- **Making overrides load on v1.7.4** by generating one collecting class: a real feature, better done with per-project modules. **Refusing to run** when an override will not load: blocks specs whose TLA+ definitions are correct fallbacks. **Inferring a failed load from a missing 2168 line**: the line is absent for every override written with `warn = false`.
- **Scanning all of TLC's arguments to understand them**: only the flags in the table are looked at, so there are fewer things to keep in step with TLC.

## Tests that prove it

- `tests/unit/tlc/test_invocation.py`, `test_command.py`: the preflight's order and rules, the passthrough table row by row, spec and cfg resolution, the classpath order, and the command built from an invocation.
- `tests/unit/tlc/test_overrides.py`: which override classes are passed, each check, and the hints.
- `tests/unit/java/test_launcher.py`, `test_launcher_argv.py`, `test_lifeline_jar.py`: the two run functions with the fake `java` as a real child, the signals at exact moments, the JVM options in order, the shipped agent jar.
- `tests/unit/tlc/test_runner.py`: the whole frame with a collecting reporter: the order of the reporter calls, two signals, a closed stdout, the checkpoint deferral.
- `tests/unit/tlc/test_rundirs.py`, `test_rundirs_locks.py`, `test_resume_command.py`: settle, the sweep, `cache clean`, the lock rules (the second look, the inherited lock), the note and the resume command.
- `tests/stateful/`: the three TLA+ specs mirrored as Hypothesis state machines against the real code ([specs/README.md](../../specs/README.md#the-stateful-tests)).
- `tests/lifeline/`: the agent with a real JVM, the shipped jar against its source, and the REPL on a pseudo-terminal (needs a JDK; `uv run poe test-lifeline`).
- `tests/features/tlc*.feature`: the run from the command line, including the preflight order and `--show-command`.
- `tests/integration/test_runner.py`: real TLC: encoding, cfg layouts, run folders, workers, and a kept run resumed to its end.
