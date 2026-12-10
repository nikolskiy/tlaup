# Testing

How tlaup is tested: where the tests stand, what replaces the outside world, the feature-file vocabulary, the captured data, and the rules every test follows. How to run the suites is in [development](../contributing/development.md#environment-and-commands); the harness's files are in its [code map](../contributing/development.md#code-map). Code: `tests/`.

## The approach

Test at a boundary, with real recordings at the edges.

| Boundary | What is tested | Form |
| --- | --- | --- |
| The command line | Everything `tlaup` does: exit code, stdout, stderr, the files it leaves. | pytest-bdd feature files (`tests/features/`), in-process where that can see the result, as a real process where it cannot. |
| The `tlaup_parse` package | Text in, parsed result out. | Golden files in plain pytest (`tests/parse/`), property tests for values. |

| Edge | Replaced by | Never |
| --- | --- | --- |
| Processes (`java`, `javac`, `git`, an editor) | Small fake executables (`tests/fakes/`) on a `PATH` that holds nothing else. The fake `java` replays captured output. | A patched `Popen`. |
| The network (GitHub) | Recorded answers (`tests/recordings/github/`) served by `responses`; sockets are blocked. | A patched function of ours. |
| Time | A clock and a sleep function passed in (`tests/clock.py`). | The wall clock, `sleep`, modification times. |

The captured TLC output links the two boundaries: the same `.out` files are parsed by the golden tests and replayed by the fake `java` in the feature files, so a parser bug fails in two places and no feature file holds invented output. Below the boundaries a small set of plain tests stays where a scenario fits badly: pure functions given real files, a reporter given events and in-memory consoles, and the pieces that sit on an edge (the launcher, the run frame, the GitHub client, the run-folder locks) driven with that edge's fake. Above them, the integration tests (`tests/integration/`) are the only ones that run real Java and real jars. The parts where processes race also have Hypothesis state machines mirroring their TLA+ specs ([specs/README.md](../../specs/README.md#the-stateful-tests)).

## The pieces

- **Isolation** (`tests/conftest.py`, autouse): every test gets a temporary home, working folder and `TLAUP_HOME`, a fixed terminal (`NO_COLOR`, `TERM=dumb`, 100 by 40), `TZ=UTC`, a `PATH` with only the fake launchers, a closed local port as the tool repository, and no sockets. `tests/test_isolation.py` checks that nothing escapes it, and `uv run poe test-clean` checks the real home after a run.
- **Golden files** (`tests/parse/golden/`): real output filed by tool and build, each folder with `cases.toml` (command, exit code, where it came from) and `build.toml` (the jar), plus hand-made framing cases in `synthetic/` with a `.why` each. `facts.py` holds exact facts written from reading the captures before the parser existed; they hold on every build of their release line and are run against live TLC too. `scripts/capture_golden.py` captures a build again.
- **The fakes** are real executables started from an argument list, scripted by the `fakes` fixture, which reads what they logged. An unscripted start fails with 127, so a test never starts something it did not plan. The fake `java` replays a golden case's stdout and stderr, can hang, write checkpoint files, ignore or answer a signal, and log what it received; the fake `javac` copies prepared class files (`tests/fakes/classes/`, with their sources and how they were compiled in its README).
- **Feature files and the step vocabulary** (`tests/features/`, `tests/steps/`): a closed list of steps in plain words; a new step needs a reason in its pull request, and a scenario that would need a one-off step is usually a plain test instead. Paths may use the placeholders `{home}`, `{work}`, `{tools}`, `{modules}`, `{runs}`, `{config}` and `{kept}`. `tests/unit/test_harness.py` checks that each form of the vocabulary finds exactly one step.
- **In-process unless a real process is needed.** `I run "<command>"` calls the app in-process. Five situations need a real process, and each has its own step: the command passes the terminal through (`tlc --raw`, `repl`); a pipe whose reader goes away; a signal; a terminal (a pty of a given size, read through a terminal emulator); and an environment variable the interpreter reads at start (`PYTHON*`, `LC_ALL`, `LC_CTYPE`, `LANG`). The in-process step itself refuses the first and the last, which the scenario's words do not show, so nobody decides case by case.
- **Expected files** (`expected/` beside a test): `assert_matches` compares with a plain text file; `pytest --update-expected` rewrites them and lists every file it wrote, to be read before committing. Volatile parts are removed where they arise (the injected clock, the fake's `replace` field), not normalised in the helper, so a file shows exactly what a user sees. A JSON document on stdout is compared by value with its expected file, or one value at a key (`errors.0.kind`), so its indentation and key order are not what a scenario states.
- **Coverage** runs with `uv run poe test` only, with branch coverage, including real processes (`coverage` patches `subprocess`), and fails under 95 % for the whole suite; there is no per-file threshold. Warnings are errors.

## Rules for writing tests

Each is checked in review; the second, third and tenth are also enforced by hooks and by the steps.

1. **Test through a boundary**: the command line, the `tlaup_parse` API, a pure function on real files, a reporter given events, or a piece on an edge with that edge's fake. A function in the middle called with hand-built internals of another is tested through one of these.
2. **No patching of our own code.** `unittest.mock.patch` is banned by ruff, and a pre-commit hook rejects `monkeypatch.setattr`, `setitem` and `delattr` in `tests/` outside `conftest.py` (one named exception wraps the standard library's `flock`).
3. **Tool output is captured, never typed.** Message-framed or multi-line output of TLC, SANY or the translator comes from a file under `tests/parse/golden/`; a hook rejects the marker text in test files. Exceptions: `synthetic/`, Hypothesis strategies, and single values or short strings given to one function.
4. **Assert state and results, not wording**: exit codes, files, parsed fields, Java's arguments. Wording is checked only through expected files, reviewed as a whole.
5. **No sleeping, no clock, no modification times, no dependence on order.** Wait for a condition with a timeout, never for an amount of time. One scenario depends on the real clock by its nature: the live layout redrawing while TLC is silent. Tests run in random order (`pytest-randomly`).
6. **A test must be able to fail.** A fix shows its new test failing before the fix.
7. **Environment through `monkeypatch` only**, never by assigning to `os.environ`.
8. **No module-level state** in test files.
9. **One fixture, one job**; a fixture that needs another edge's fake asks for it by name.
10. **In-process unless one of the five situations above applies**, and then the step that situation names.

## Considered and rejected

- **Plain pytest scenarios plus runnable documentation**: fewer moving parts, but feature files read better, and a fixed vocabulary contains the cost of step definitions. **`behave`**: a second runner beside pytest, so fixtures, coverage and isolation would exist twice. **Steps that take arbitrary Python or shell**: bring the anti-patterns back.
- **Many small unit tests with mocks**, as 0.8 had: its parser tests used typed output and passed while every real trace parsed to zero states.
- **Feature files for the parser**: a failing scenario would say "output differs", not "state 2 has the wrong value".
- **A snapshot library**: one more dependency and file format; a small helper over plain text files reads well in a pull request.
- **A fixture that makes `Popen` raise unless marked**: guards by patching and says nothing about what was started. **A local HTTP server for GitHub**: needs plain HTTP, which the client refuses. **An interface of our own in front of the HTTP library**: the code worth testing would sit behind the fake.
- **Normalising volatile parts in the expected-file helper**: hides what a user would see.
- **Coverage on every run**: slows the single-test loop. **Leaving real processes out of the figure**: would push towards in-process tests that cannot see the signal, pipe and raw paths.

## Tests that prove it

- `tests/test_isolation.py`, `tests/unit/test_test_clean.py`: isolation and the clean-home check.
- `tests/unit/test_fakes.py`: each fake as a real child, every script field.
- `tests/unit/test_harness.py`: the vocabulary finds exactly one step per form, the real-process steps, the terminal emulator, the refusals of the in-process step.
- `tests/unit/test_expected.py`, `test_clock.py`, `test_jars.py`, `test_github_fixture.py`: the helpers.
- `tests/parse/test_golden_files.py`: the golden files and their tables agree.
- The pre-commit hooks `no-patching-own-code` and `no-typed-tool-output`, and ruff's banned-API rule.
