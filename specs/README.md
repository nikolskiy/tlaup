# TLA+ specs of the concurrent parts

Three small TLA+ specs of the parts of tlaup where several processes change shared state in steps that can interleave: the run folders, the tools store, and the launcher's signal handling. They were written and checked with TLC before the code was built, and the code follows them; the stateful tests in `tests/stateful/` check the real code against the same rules. They are not part of the product and nothing imports them. Together with this README they are the floor plan of the concurrent parts; the [runner floor plan](../docs/architecture/runner.md) and the [tools store floor plan](../docs/architecture/tools-store.md) describe the rest of those areas.

| Spec | Models | Code |
| --- | --- | --- |
| `RunFolders.tla` | Run folders under `<cache>/runs/` and their lock files: start, sweep, `cache clean`, `-recover`, keeping asked for per run, checkpoints, a killed tlaup whose TLC holds its locks and then ends. | `src/tlaup/tlc/rundirs.py` |
| `ToolStore.tla` | The tools store: install, upgrade, uninstall and pin under the store lock, downloads outside it, readers with no lock, `.tmp/` cleanup. | `src/tlaup/versioning/store.py`, `install.py` |
| `Signals.tla` | The launcher's signal handling round one child, the checkpoint deferral, and a tlaup that dies with the lifeline ending its child. | `src/tlaup/java/launcher.py` |

## Checking them

```bash
TLA2TOOLS=<path to tla2tools.jar> ./check.sh
```

`check.sh` runs TLC on every `.cfg` here and under `variants/`, and compares the result with the first line of the `.cfg`, which says what TLC should report: `ok`, or the property that is violated. A pattern runs a part: `./check.sh Signals`. One config by hand:

```bash
java -cp <path to tla2tools.jar> tlc2.TLC -workers auto -config variants/RunFolders-no-recheck.cfg RunFolders.tla
```

It needs Java 11 or newer and a released `tla2tools.jar`. TLC's state files go to `states*/` beside the specs, which `.gitignore` covers.

The results below are from one run of `check.sh` with TLC 2026.05.26.235334 (rev 4ba7d88; the jar published under the tag `v1.8.0` on 2026-05-26, SHA-256 `237332bd…2a4fb`), OpenJDK 25.0.5, Linux, 12 cores, `-workers auto`, breadth-first. All 34 configs came out as their first line expects, in 3 h 41 min for the whole set; four configs take most of it (`RunFolders`, `one-process-three-ids`, `windows` and `no-hour-rule`, 41 to 65 minutes each).

A spec has three kinds of config. The one named after it is the design as built, with every property that should hold. A variant with `expect: ok` is the design under another answer to a question, or with an option that was not taken. A variant with `expect: violated` shows that a property does not hold, on purpose: a flaw the design avoids, the reach of a risk it accepts, or a first wording of a property that said too much. TLC stops at the first violation, so those state counts are not sizes and change a little from run to run.

## What the specs found

Every counterexample, and a few things found while writing the models, with what the code does about each. Nothing here changed what a user sees outside a race between two tlaups.

Run folders:

- **Removing a lock file before releasing its lock.** In that instant a second process can already hold the lock of a new file under the same name, so "only one holder per name" is false for a moment. It is safe because removing the lock file is the last step done under the lock (`until-release`).
- **The lock library must look at the file again once it holds the lock.** Without that second look a process can hold a lock on a file that is no longer at the name; with three processes two hold "the lock" of one name, and a run folder can be deleted under a live TLC (the `no-recheck` variants). `filelock` has the second look from 4.2.1; the versions from 3.20.4 to 3.29.4 also unlink the name on release, which breaks exclusion another way (`unlink-on-release`). So tlaup needs `filelock>=4.2.1`, and the run's own lock is tlaup's `RunLock`, which has the second look written in and never unlinks.
- **A resume into the folder of a killed tlaup whose TLC still runs** would get a free lock and start a second TLC on the same checkpoint. On Linux and macOS the JVM inherits the run's locks, and the lifeline ends it within about two seconds, so this cannot happen. On Windows and network file systems the lock does not follow the JVM, and the window of those seconds remains (`windows-recover`, `windows-delete`); it is accepted.
- **On Windows, a resume in that window that stops before its own TLC starts** can decide to delete the folder before the orphan TLC commits a checkpoint into it, and then delete the checkpoint with it (`windows-checkpoint`). It needs a forced kill, a resume within about two seconds, and that resume failing early. Accepted with the rest of the window.
- **`cache clean` and the checkpoint of a killed run that asked to be kept.** `cache clean` without `--all` uses the sweep's rule and spares it (`checkpoint-clean` shows the other choice failing).
- **A folder kept by a resume that asked to be kept, although its own run did not,** must be written as kept; otherwise a later resume without `--keep` deletes it (`keep-not-written`). Settle writes `"keep": true` whenever it keeps, and a resume of a folder that says keep or kept is a kept run.
- **Taking an entry's lock creates its lock file,** so a sweep can leave a new empty lock file; the one-hour rule removes it later (`NothingLeft` holds).

Tools store:

- **Where a mutation reads what it decides on.** Read before the store lock, a second install replaces the first one's pin, an uninstall leaves the pin on the build it removed, and `pin` writes a build that was removed meanwhile, with nobody killed (the `stale-pin-*` variants). Everything a mutation decides on is read under the lock.
- **An install that finds its build installed** must check again under the lock: another tlaup may have removed it, and the install would pin a build that is gone (`stale-install-found`). The install starts again instead.
- **An uninstall killed between removing the pinned build and clearing the pin** leaves a pin naming a removed build (`kill-dangling-pin`). The order stays (`unpin-first` shows the other order holds too); the dangling pin is treated as nothing pinned, and the next install pins.
- **A build removed between the preflight's look and Java opening the jar** makes Java fail with its own message and exit code 1 (`reader-gone`). Readers take no lock, so this stays possible; nobody asked to close it.
- **The lock file of a `.tmp/` folder** needs removing too; the cleanup uses the run folders' rule for it.

Signals:

- **The exit code follows the first signal recorded by the time the launcher saw the child gone,** not the first that arrived before the child exited: a signal in between looks the same to tlaup (`exit-code`).
- **A signal between the run function's look and starting the child** does not stop the start; the child is attached before the recorded signal is looked at, and then stopped (`start-after-signal`).
- Two signals that both land before the child is attached count as one for the child, which gets `terminate()` and not `kill()`; the grace period bounds the wait.

## RunFolders

**Models.** Two or three tlaup processes. A run is the steps of a start one at a time: create the lock file; take its lock (an open and a flock, apart); for `-recover`, take the recovered folder's lock; make the folder; write `run.json`; sweep. Then TLC, which writes checkpoints in two steps (the `.tmp` files, then the commit) at any moment or never, and may stop between them, leaving a checkpoint that is not complete; settle; and the end, where the folder is kept and released, or deleted with its lock file and released, first the run's own and then the recovered one. Each run is started with or without `--keep`, and a run that resumes from a folder whose run asked is a kept run too. A sweep and `cache clean`, with and without `--all`, list the entries and visit each: open its lock file, try the lock once, look and act, release. Any step of a start can fail, a lock wait can time out, and a tlaup can be killed anywhere. With `LockFollowsTLC` a kill hands the run's locks to its TLC (`TLCOwn`, `TLCRec`), and the TLC's end, `OrphanExit`, releases them; under `FairSpec` that end is fair, which is the lifeline. With `UnlinkOnRelease` a visit's `FileLock` also unlinks the name when it releases. A lock file ages past one hour at any moment.

Settle keeps a folder only when the run did not finish, asked to be kept and holds a complete checkpoint. The sweep never removes a kept folder, removes an unsettled one at once unless it asked to be kept and is complete, and removes one with no `run.json` only when it finds it over 30 days old. Names and files are apart: a lock is on a file, a lock file is opened by name and created when it is not there, and an unlink removes whatever file is at the name. That is the behaviour of `open`, `flock` and `unlink`, and of `filelock` 4.2.10 as read from its source.

**Leaves out.**

- Ages of folders are not state. Each visit of a sweep chooses what it finds: young, over a day, over 30 days. That lets every order of ageing happen, and more.
- "Delete the folder, remove the lock file" is one step. A deletion can fail and leave the folder; it cannot remove half of it.
- A run with the user's own `-metadir`; a folder made by a command pasted from `--show-command`.
- What is inside a folder beyond "has `run.json`", "is kept", "has a checkpoint". The note and the resume command.
- Windows' file semantics. The Windows variants keep POSIX files and only switch the inherited lock off: the window the lifeline alone leaves. The release-time unlink is left out for Windows on purpose: every `filelock` version deletes the lock file on release there, but Windows refuses to delete a file any process has open, and every holder and waiter keeps it open without delete sharing, so the delete cannot remove another holder's file.
- More than one SIGKILL in a behaviour, and the time the lifeline takes (the orphan's end is some later step).
- `cache clean <run-id>` as an action of its own: it is `cache clean --all` for one entry.

**Properties.** `NoDeleteUnderTLC` (no folder is deleted while a TLC works in it), `OneTLCPerFolder`, `KeptSurvives` (only `cache clean --all`, or the end of a run that resumed from a kept folder and finished, removes a kept folder), `LockExclusive` and `NothingLeft` (nothing is left behind but what stays on purpose). Also `HeldIsCurrent` (a held lock is on the file at the name), `LiveRunLocked` (a live run that has made its folder holds a current lock on it, and with `LockFollowsTLC` so does the TLC of a killed one), `CheckpointSurvives` (the folder of a run that asked to be kept and holds a complete checkpoint survives unless its own run finished), `KeptIsComplete` (settle keeps only a complete checkpoint), and `LockExclusiveUntilRelease`, which is expected to fail. `NoDeleteUnderLiveTLC` and `OneTLCPerFolderUnlessKilled` are weaker forms that allow a killed tlaup's TLC, for the Windows variant.

**Two questions it answers.**

1. *Can a process that opened the old file and one that creates the new one both believe they hold the lock?* With `Recheck` (the lock library looks at the link count of the file it locked, and tries again if it is zero): no, in every config checked. Without it: yes (`three-no-recheck`), and with two processes one of them holds a lock on a file that is no longer at the name (`no-recheck-stale`).
2. *Does the one-hour rule close the gap between creating a lock file and locking it?* With `Recheck` the gap is closed without the rule: `no-hour-rule` passes with the rule switched off. Without `Recheck` the rule is what closes it: `no-recheck` passes, `no-recheck-no-hour-rule` fails, and so does `no-recheck-stall`, where an hour passes while a run is between its steps.

**Results.** Constants not named are those of `RunFolders.cfg`: two processes that may each do everything, two run ids, six lock files at once, one SIGKILL, `Recheck`, `HourRule`, `Stall` (an hour can pass during a start or a visit), `DeleteMayFail`, `CleanSparesCheckpoint`, `LockFollowsTLC` and `KeptMeansKeep` on, `UnlinkOnRelease` off.

| Config | What differs | Expect | Result | Distinct states | Time |
| --- | --- | --- | --- | --- | --- |
| `RunFolders` | As built: a lock library that re-checks and keeps its file on release, the JVM inheriting the run's locks (Linux, macOS), keeping asked for per run, `cache clean` sparing a resumable checkpoint. | holds | as expected | 94,046,877 | 51 min 34 s |
| `checkpoint-clean` | The option not taken: `cache clean` without `--all` removes the checkpoint of a killed run that asked to be kept. | `CheckpointSurvives` fails | as expected | 1,094,776 | 20 s |
| `keep-not-written` | A folder kept by a resume is not written as kept (`KeptMeansKeep` off); one process, three run ids. | `KeptSurvives` fails | as expected | 3,062,778 | 51 s |
| `liveness` | `NothingLeft` under `FairSpec`, with the orphan's end fair. No symmetry (it is not sound for liveness); deletions succeed. | holds | as expected | 8,921 | 25 s |
| `no-hour-rule` | With a lock library that re-checks, the one-hour rule is not what keeps runs safe. | holds | as expected | 77,673,592 | 40 min 33 s |
| `no-recheck-delete-fails` | No re-check, and a folder deletion fails. | `NoDeleteUnderTLC` fails | as expected | 2,223,773 | 37 s |
| `no-recheck-no-hour-rule` | No re-check and no one-hour rule: the rule is what closes the gap then. | `NoDeleteUnderTLC` fails | as expected | 385,464 | 8 s |
| `no-recheck-stale` | No re-check: a sweep ends up holding a lock on a file that is no longer at the name. | `HeldIsCurrent` fails | as expected | 7,380 | 1 s |
| `no-recheck-stall` | No re-check, and an hour passes during a start. | `NoDeleteUnderTLC` fails | as expected | 689,786 | 13 s |
| `no-recheck` | No re-check; nothing stalls for an hour, no deletion fails. The lock invariants are left out here: `no-recheck-stale` shows they do not hold. | holds | as expected | 8,265,779 | 2 min 48 s |
| `one-process-three-ids` | One process that may start runs, sweep and clean, three run ids, so a folder can be resumed twice and a resume resumed. | holds | as expected | 130,585,603 | 1 h 05 min |
| `three-no-recheck` | No re-check: two lock objects both hold the lock of one name (needs three processes). | `LockExclusive` fails | as expected | 16,026 | 2 s |
| `three` | Three processes, one of which starts runs; one run id; nobody is killed. | holds | as expected | 1,974,333 | 42 s |
| `unlink-on-release` | A `FileLock` that unlinks the name when it releases (filelock 3.20.4 to 3.29.4) removes the lock file of whoever took the lock after the holder removed its own; three processes. The reason for `filelock>=4.2.1`. | `LockExclusive` fails | as expected | 30,038 | 2 s |
| `until-release` | Two lock objects between an unlink and the release that follows it. | `LockExclusiveUntilRelease` fails | as expected | 4,370 | 2 s |
| `windows` | Windows and network file systems: the lock does not follow the TLC, only the lifeline ends it. The lock and live-run properties, the two weaker forms, and `KeptIsComplete`. | holds | as expected | 110,865,250 | 53 min 4 s |
| `windows-checkpoint` | The window on Windows reached through a resume that stops before its TLC starts: the orphan commits a checkpoint into a folder the resume has already decided to delete. | `CheckpointSurvives` fails | as expected | 5,198,815 | 1 min 24 s |
| `windows-delete` | The window on Windows: in the seconds before the lifeline ends a killed tlaup's TLC, its lock is free and a sweep or `cache clean` deletes its folder. | `NoDeleteUnderTLC` fails | as expected | 30,799 | 2 s |
| `windows-recover` | `-recover` in that window starts a second TLC on the same checkpoint. | `OneTLCPerFolder` fails | as expected | 830,920 | 15 s |

`liveness` checks `NothingLeft` under `FairSpec`: every step of a command is taken in the end, a lock that keeps becoming free is taken, a sweep finds each folder old enough in the end, lock files age, sweeps keep coming, and the TLC of a killed tlaup ends. Its model is small on purpose: one process that starts runs, one that sweeps and cleans, one run id, no symmetry. A model with two run ids (1.3 million states) was stopped after 35 minutes inside the liveness check, with no answer.

## ToolStore

**Models.** Two or three tlaup processes and an upstream that publishes new bytes under a name at any moment. Install: look at upstream and the store, lock a `.tmp/` folder, make it, download, take the store lock, add (or find the same name and bytes there and discard), pin if nothing is pinned, release. Upgrade: the same, then move the pin if it named the build that was compared, and remove that build. Uninstall: take the lock, rename the build into `.tmp/`, delete it there, clear the pin if it named it. Pin. A reader: read the pin, look the build up, then Java opens the jar, with no lock. Any command can give up at the download or at a busy lock, and a tlaup can be killed anywhere, which leaves its `.tmp/` folders for the next mutation's cleanup.

`ReadUnderLock` chooses where a mutation reads what it decides on: under the lock, as built, or before it. `UnpinFirst` is the uninstall order that was not taken. `CheckInstalled` is the "already installed?" test of an install.

**Leaves out.**

- Folder names. A build is a name and a version of its bytes, and an id stands for exactly one build; the `-2` suffix rule is not modelled. So "a reader never opens another build than the pin named" is true here by construction, and `NoDuplicate` only says that no action adds a second copy.
- The lock files under `.tmp/` as files. A `.tmp/` folder is locked or not; whether removing such a lock file is safe is the question `RunFolders` answers.
- `--force` and repair in place, `tool list`, the lookup cache, everything about the network except "what upstream publishes now".
- Half-written folders. `NoPartialBuild` says that only the two renames change what is in the store; that each is one rename is the code's claim, not something TLC can see.
- More than one SIGKILL in a behaviour.

**Properties.** `PinConsistent` (the pin names an installed build, except the one a killed uninstall removed, until the pin is next written), `NoPartialBuild`, `ReaderOutcome`, `NoDuplicate`, `TmpOwnerSafe` and `PinNeverMovesSilently`. Also `PinWritesInstalled` and `InstallPinsInstalled` (what is pinned is installed at that moment), `TmpLockedWhileThere`, `ReaderChecked`, and `PinConsistentAfterKill`, which is `PinConsistent` without its exception.

**Results.** Constants not named are those of `ToolStore.cfg`: two processes, two names, two versions of each name's bytes, one SIGKILL, `ReadUnderLock` and `CheckInstalled` on, `UnpinFirst` off.

| Config | What differs | Expect | Result | Distinct states | Time |
| --- | --- | --- | --- | --- | --- |
| `ToolStore` | As built: what a mutation decides on is read under the lock. Two processes, two names, two versions of each name's bytes, one SIGKILL. | holds | as expected | 6,929,692 | 1 min 8 s |
| `kill-dangling-pin` | An uninstall killed between removing the pinned build and clearing the pin. | `PinConsistentAfterKill` fails | as expected | 5,129 | 1 s |
| `no-installed-check` | An install without the "already installed?" test (`CheckInstalled` off). | `NoDuplicate` fails | as expected | 6,469 | 1 s |
| `reader-gone` | The build is removed between the preflight's check and Java opening the jar. | `ReaderOutcome` fails | as expected | 8,036 | 2 s |
| `stale-install-found` | An install finds its build installed, another tlaup removes it, the install pins it. Nobody is killed. | `InstallPinsInstalled` fails | as expected | 13,639 | 1 s |
| `stale-pin-dangles` | An uninstall that saw no pin before it took the lock removes the build an install has just pinned. Nobody is killed. | `PinConsistent` fails | as expected | 4,006 | 2 s |
| `stale-pin-missing` | `pin` finds a build, another tlaup removes it, `pin` writes it. Nobody is killed. | `PinWritesInstalled` fails | as expected | 12,897 | 1 s |
| `stale-pin-moves` | Two installs both see that nothing is pinned; the second replaces the first one's pin. | `PinNeverMovesSilently` fails | as expected | 11,505 | 2 s |
| `three` | Three processes, one name, two versions, one SIGKILL. | holds | as expected | 3,142,243 | 49 s |
| `unpin-first` | The order not taken: the pin is cleared before the pinned build is removed. | holds | as expected | 4,890,982 | 46 s |

## Signals

**Models.** One tlaup process: it enters `signals_held`, looks at `Signals.first`, starts the child, attaches it, waits, sees it gone, prints the summary, leaves and exits. Up to three signals arrive at any of those moments, each SIGINT, SIGTERM, SIGHUP or SIGQUIT. Chosen at the start, in every combination: which of the four were ignored when tlaup started; whether SIGINT is left to the child (`tlaup repl`); whether the child ends by itself or only when killed; whether the run is parsed. The process loop can fail (a closed pipe), and the grace period can run out. tlaup can die at any moment (`TlaupDies`: SIGKILL or a crash), after which no handler runs and the lifeline ends the child (`LifelineEnds`, fair unless `Lifeline` is off). In a parsed run the parser can see a checkpoint start and end while the child runs (`CheckpointBegin`, `CheckpointEnd`, the second fair), and with `Defer` a first signal between the two is held and sent on at the end.

**Leaves out.**

- Installing the handlers is one step, and so is restoring them.
- What the terminal does: a Ctrl-C that reaches the child as well is the child ending at a moment of its own.
- The reader threads, the queue, output, and a main thread blocked in a write.
- More than one child; Windows.
- Where a signal from the terminal is delivered. The model delivers every signal to tlaup. That is exact for a parsed run on Linux and macOS, whose JVM has a process group of its own. In a raw run and the REPL the child shares tlaup's group and a terminal's signal reaches both, which the model shows as the child ending at a moment of its own; no deferral applies there. SIGQUIT, which tlaup forwards to the JVM of a parsed run, changes no state.
- A stop for a closed stdout: the launcher stops the child as for a first signal, outside `Signals`; it is not a signal, a later signal kills, and the first stop's code wins.
- Where in the pipe the parser's checkpoint mark is: the model takes the mark as what tlaup sees. If TLC has begun writing `.tmp` files while the line saying so is still in the pipe, a first signal is sent on at once and breaks the checkpoint; the completeness test then drops it, so the cost is a lost checkpoint, not a wrong result.

**Properties.** `NoDefaultHandler`, `ChildNeverOrphaned`, `IgnoredStaysIgnored`, `SignalNeverLost`, `ExitCodeAsSeen`, `LateSignalChangesNothing`, `NothingStartsAfterSeenSignal`, `SignalReachesChild` (allowing the held signal), `SecondSignalKills`, `LeftAloneNotRecorded`, `IgnoredChangesNothing`, `FirstSignalWaitsForCheckpoint` (a first signal does not stop the child while a checkpoint is being written), and two liveness properties: `Stops` (once a signal is recorded, tlaup exits, whatever the child does) and `ChildEndsWithTlaup` (once tlaup is killed the child ends in the end). `ExitCode` and `NothingStartsAfterSignal` are the first wordings, which do not hold. `NoDefaultHandler` is true by the shape of the model, since entering installs every handler in one step.

**Results.**

| Config | What differs | Expect | Result | Distinct states | Time |
| --- | --- | --- | --- | --- | --- |
| `Signals` | As built. Three signals, each of four kinds, at any moment; every set of signals ignored at entry; with and without `leave_interrupt`; a parsed and a raw run; a child that ends by itself and one that must be killed; checkpoints; tlaup killed. | holds | as expected | 95,838 | 7 s |
| `exit-code` | A signal after the child has ended and before the launcher has seen it. | `ExitCode` fails | as expected | 43,779 | 2 s |
| `no-deferral` | A first signal stops TLC at once, also while it writes a checkpoint. | `FirstSignalWaitsForCheckpoint` fails | as expected | 9,678 | 1 s |
| `no-lifeline` | Without the lifeline: a tlaup killed with SIGKILL leaves its child running, and a child that ignores SIGTERM runs for ever. | `ChildEndsWithTlaup` fails | as expected | 93,814 | 2 s |
| `start-after-signal` | A signal after the run function has looked and before `Popen`. | `NothingStartsAfterSignal` fails | as expected | 2,502 | 1 s |

## The stateful tests

`tests/stateful/` has one Hypothesis `RuleBasedStateMachine` per spec, which drives the real step functions with every action of the spec as a rule and checks the spec's properties after each step, on real files, locks, signal handlers and child processes.

| File | The machine | Checks |
| --- | --- | --- |
| `test_run_folders.py` | Three processes, each with its own step objects and so its own locks; an injected clock; lock-file age set with `os.utime`; `keep` per run, two-step checkpoints, and a child process for each started TLC that inherits the run's locks (skipped on Windows). | `NoDeleteUnderTLC`, `OneTLCPerFolder`, `KeptSurvives`, `CheckpointSurvives`, `LockExclusive`, `HeldIsCurrent`, `LiveRunLocked`; that a lock attempt succeeds exactly when no other lock object holds the lock; that settle keeps exactly when the run did not finish, asked to be kept (or resumes a folder that asked or was kept) and the checkpoint is complete. |
| `test_tool_store.py` | Two processes, each with its own store object; upstream is a table of the test's own. Four plain tests replay, step by step, the counterexamples of reading before the lock and of an install that finds its build installed. | `PinConsistent`, `PinNeverMovesSilently`, `PinWritesInstalled`, `InstallPinsInstalled`, `NoPartialBuild`, `NoDuplicate`, `TmpOwnerSafe`, `ReaderOutcome` (the jar a reader opens has the SHA-256 of the build the pin named). |
| `test_signals.py` | The test process is the tlaup of the spec: it enters `signals_held`, runs a real child a step at a time, and sends itself real signals between the steps; the grace period runs on an injected clock; the child carries a lifeline and two rules mark a checkpoint; a stand-in tlaup in a child process is killed in a test of its own. | `NoDefaultHandler`, `ChildNeverOrphaned`, `ExitCodeAsSeen`, `SignalNeverLost`, `LateSignalChangesNothing`, `IgnoredStaysIgnored` (the child's own dispositions are read from `/proc`), `NothingStartsAfterSeenSignal`, `SignalReachesChild`, and that `Signals.first` and `count` are what the model says after every step. |

Each file also has a plain test with a second Python process. For the two that use locks it confirms that a lock object in the test process is refused, and refuses, exactly as another process is. For the signals it confirms that a signal from outside is recorded as one the process sends itself, and that the handler has run when `os.kill` returns.

**How strong they are.** Before the real code existed, each machine ran against a small throwaway model of its step functions, broken on purpose one way at a time: twenty-two broken models, each run twice with 200 examples and no shrinking. The signals machine caught all seven of its own both times. The run-folder machine always found a lock that is not held or not taken, and at least once missed a kept folder removed too early by one step, which the unit tests of the run folders cover with an injected clock. The store machine found a cleanup that ignores locks, a removal that is not a rename, and an upgrade that moves the pin or removes a build it should not, but missed the four mistakes of reading before the lock; the four replay tests catch those every time. So a race that needs one command to wait while another takes four steps is found by chance or not at all, which is why those counterexamples are also plain tests.

**How to run them.** `uv run poe test` runs the three files with the rest; this runs them alone:

```bash
uv run pytest tests/stateful --no-cov
```

`CI=1` gives the 200 examples of the CI profile; the development profile runs 50.

## What was not checked

- The specs say what one reader understood of the design, and no second reader has compared each with the code. The store spec as first written was wrong in a way that hid a flaw, and TLC was content; the stateful test found it.
- The bounds: two processes for most results (three for configs with one run id), two run ids (three for one config with one process), two names with two versions each, one SIGKILL, three signals. A flaw that needs more is not found. Run ids are never reused, so with two run ids a behaviour has one run and one resume; `one-process-three-ids` reaches a folder resumed twice, or a resume resumed. `liveness` has one run id, so `NothingLeft` is not checked with `-recover`.
- Liveness for the run folders in the small model only.
- Anything inside one step: the two system calls of a rename, a folder half deleted, a handler half installed.
- Windows and macOS. Network file systems, where `flock` may not hold. The Windows variants of `RunFolders` switch the inherited lock off on POSIX files; they are not a model of Windows.
- The lifeline agent and the inherited lock themselves: the specs assume that the agent ends the JVM and that the JVM's duplicate keeps the lock. Both were tried on real systems, and the unit tests of the run folders and the launcher pin them.
- Whether a machine catches a mistake in the real step functions is known only from the broken throwaway models.
