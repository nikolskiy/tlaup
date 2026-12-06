# Why tlaup works the way it does

Questions that cut across the code, each answered once. A question that belongs to one area is answered in that area's [floor plan](architecture/README.md), and listed here with a pointer.

## What do tlaup's exit codes mean?

tlaup's own codes come in four families, plus the codes of the signals and of the tool it runs:

| Code | Meaning | Examples |
| --- | --- | --- |
| 0 | Success. | |
| 2 | Usage error: the command line is wrong. | An unknown option, no command at all, a version that matches several builds where tlaup does not ask, `latest`, `--workers` together with `-workers` after `--`. |
| 3 | Not set up: something about the installation must be fixed first. | Nothing installed or pinned, the pinned build missing, no Java or one too old, an invalid config file. |
| 4 | Not found: something the command named does not exist. | The spec, the cfg, a version, a module, a config key. |
| 5 | Failed: the operation was valid and did not succeed. | A network error, the rate limit, a download that does not verify, a `javac` error, a file that cannot be written, an internal error. |
| 130, 143, 129 | Stopped by Ctrl-C, SIGTERM or SIGHUP, set by tlaup whatever the tool returned. | |
| 141 | The reader of tlaup's output went away (`tlaup tool list \| head -1`), on every system. | |
| any other | The wrapped tool's own code, unchanged. | `tlaup tlc`: 1, 10 to 14, 75 to 77, 150 to 153, 255. |

**tlaup never returns 1 itself**, so a 1 always comes from Java or the tool (TLC rejecting its arguments after `--`, the JVM rejecting an option), and a script can tell the two apart. The tool's code passes through unchanged, with one exception: `tlaup sany` returns 150 when SANY reported an error, the code `tlaup tlc` returns for the same spec, because SANY itself returns 0 for semantic errors. What each TLC code means is a table in `tlaup_parse.describe_exit_status`, and the result line of a run shows it beside the verdict, which is read from TLC's messages: TLC can exit 0 having found errors (`-continue`), so the code alone does not say what the run found ([parser](architecture/parser.md)). How the codes are mapped is in the [overview](architecture/overview.md#the-shared-pieces).

## What goes to stdout, and what to stderr?

**stdout carries the result; stderr carries everything about getting there.** The result is the verdict and the exit code's meaning, each error with its trace, TLC's warnings, diagnostics in the form `path:line:col: severity: message`, the spec's own output, statistics and coverage, and for other commands what was asked for (the `tool list` table, the path of `tool path`, the command of `--show-command`). stderr has the header, progress or the live layout, tlaup's own `error:`, `warning:` and `hint:` lines, notes of what it did, questions, download progress, and what TLC wrote to its own stderr. So `tlaup tlc Spec > result.txt` holds the result and nothing else, and a failed preflight leaves stdout empty. Diagnostics go to stdout because for `tlaup sany` they are the result. `--raw` gives TLC tlaup's own streams, unmerged.

## How do I name a TLC build?

| Typed | Means |
| --- | --- |
| `v1.7.4`, `1.7.4` | The tag `v1.7.4`; a name is tried as typed, then with `v` in front. |
| `stable` | The highest-numbered release that is not a prerelease or draft and has a `tla2tools.jar`. |
| `rolling` | The release tagged `rolling`. |
| `rolling@bc1b506` | The build of that name from that commit; seven or more digits. |
| `rolling@2026.11.15.002146` | The build of that name with that build time, for a commit built twice. |
| `rolling@sha256:7e53aa636dac` | An installed build told apart only by its jar's SHA-256. |
| `2026.11.15.002146` | The installed build with that build time, under any name. |

`latest` is refused with a hint naming `stable` and `rolling`, because "latest" could mean either, and an address is refused because installing from a URL is not supported. Every command that takes a version parses it the same way, and tlaup prints a build in the shortest of these forms that names it alone, so what it prints can be typed back.

## What does `rolling` mean, and how are builds ordered?

`rolling` is upstream's release of that name, rebuilt from the main branch; each build has a build time in its manifest, shown as a CalVer such as `2026.11.15.002146`. It sorts above every numbered version. Numbered tags sort by number (a suffix such as `rc1` below the plain number); builds of one name sort by build time, newest first. Nothing is ordered by GitHub's list order or by publication dates. Since the tag moves, two builds of `rolling` can be installed side by side; installing never removes one, and `tool upgrade` replaces the one it compared ([tools store](architecture/tools-store.md)).

## Which TLC builds are supported?

The latest stable release (`v1.7.4` today) and the current rolling build. Both are captured as golden files, run in CI with the oldest and newest supported Java, and parsed by one parser that accepts what either prints, without branching on the version. Older builds usually work; nothing is promised for them.

## Does tlaup work on Windows?

It is not supported and has no Windows CI, but the code is written so that it should work: paths, signals where Windows has them, and a closed pipe read as on Linux and macOS. The parts that cannot work the same are named where they matter, for example the run folder's lock, which does not follow the JVM on Windows ([specs](../specs/README.md#what-the-specs-found)).

## Why no aliases, shims or migrations for old names?

The project makes clean breaks while it has few users: a renamed command, setting or folder is renamed, with a changelog entry saying what it was and what it is now. An alias for an old name is one more thing to keep working and to explain. From 0.9.0 on, a minor version may break things and a patch version only fixes ([conventions](contributing/conventions.md#compatibility-and-versions)).

## Why does tlaup not ask before it removes something?

Naming a thing is the confirmation: `tlaup tool uninstall v1.7.4` removes it. tlaup adds no new questions; it makes removals safer instead (a build is moved out in one rename, the pin is cleared and never moved to another build) and says what it did. The only questions are which of several matching builds is meant, on a terminal, and the first run's choice between stable and rolling. Scripts and CI never get a question; they get an error naming the choices, or `--yes`.

## Why does tlaup have so few TLC options of its own?

Every option of tlaup's own must be kept in step with TLC. There are three: `--cfg`, because tlaup checks the file and passes the one it checked; `--coverage`, because the reporter shows the coverage after the run; and `--workers`, which almost every run sets. Everything else goes after `--` unchanged, and tlaup looks at only a short list of those flags, to avoid conflicts ([runner](architecture/runner.md#the-spec-the-cfg-and-the-working-folder)).

## Why do environment variables start with `TLAUP_`?

So they belong to tlaup alone: `JAVA_OPTS` is read by other Java programs, and a value meant for them used to change TLC's heap. Every setting but `java.opts` has a `TLAUP_` variable, and `TLAUP_HOME` moves all of tlaup's folders at once, which is how the tests and CI keep away from real folders ([configuration reference](reference/configuration.md)).

## Answered in a floor plan

- Why is the parser a package of its own, and why does it never lose output? [Overview](architecture/overview.md#two-packages-in-one-wheel), [parser](architecture/parser.md).
- Why are traces read from TLC's text and not from its JSON? [Parser](architecture/parser.md#considered-and-rejected).
- Why does TLC run in the folder tlaup was started from, while `sany` and `pcal` run in the spec's folder? [Runner](architecture/runner.md#the-spec-the-cfg-and-the-working-folder), [other tools](architecture/other-tools.md#sany).
- Why is a run folder kept only when asked, and why does a resume repeat `-fp` and `-seed`? [Runner](architecture/runner.md#run-folders).
- What happens to TLC when tlaup is killed? [Runner](architecture/runner.md#the-launcher).
- Why does the first run ask stable or rolling, and why does an install never move the pin? [Tools store](architecture/tools-store.md#the-commands-rules).
- Why do `sany`, `pcal` and `repl` have commands of their own, kept thin? [Other tools](architecture/other-tools.md).
- Why does a module compile against so little? [Modules and Java](architecture/modules-and-java.md#modules).
- Why are some parts specified in TLA+? [specs/README.md](../specs/README.md).
- Why are the tests feature files with a fixed vocabulary and fakes at the edges? [Testing](architecture/testing.md).
- Why is a release a pull request, tagged only after the upload? [CI and release](architecture/ci-and-release.md#releases).
