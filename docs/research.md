# What was researched

Before the 0.9 rewrite was designed, the questions below were answered by running TLC, SANY and the PlusCal translator, reading upstream's sources and GitHub's API, and trying libraries on Linux, macOS and Windows, in November 2026, against TLC `v1.7.4` and the rolling build `2026.11.15.002146` (the same jar as `v1.8.0` then). Each line says what was asked, why, and the gist of the answer. The captured output that tests need is in `tests/parse/golden/` and `tests/recordings/`.

## TLC's output and behaviour

- **What does TLC print in `-tool` mode, for every kind of result?** To parse real output instead of guesses. Twenty cases per build first, then 164 more with stdout and stderr apart: messages nest, sometimes in the middle of a line; `-tool` stderr is empty but for one v1.7.4 line; `-difftrace` can be completed by carrying variables forward; `-dfid` has codes of its own; `-continue` can exit 0 with errors found.
- **Can TLC's JSON traces replace parsing values?** To avoid a value parser. No: `-dumpTrace json` exists on rolling builds only, and it loses types (sets, sequences, tuples and functions on `1..n` are all arrays; model values look like strings).
- **What exit codes do TLC and the JVM return, and what happens on a signal?** To design tlaup's own codes around them. TLC uses 0, 1 for usage, 10 to 14, 75 to 77, 150 and 151 (and documents 152 and 153), and 255; a missing cfg is 255 on v1.7.4 and 151 on rolling; codes 3 to 9 were free; 0.8 left the JVM running on SIGTERM.
- **Where does TLC look for a relative `-config`, and for paths after `--`?** Because 0.8 passed a file name and TLC read a different file. A relative `-config` is read against the spec's folder; every other path flag against the starting folder; TLC never resolves symbolic links; Windows collapses `..` as text.
- **What does TLC do with its `-metadir` folder?** To clean up safely. One timestamped folder per run, kept after a violation, a signal or a crash; two v1.7.4 runs in one second collide; deleting it during a run can crash TLC; TLC creates missing parents itself.
- **Does TLC checkpoint without being asked, and how often does it write?** To decide what to keep. Every 30 minutes on both builds; a resume that does not repeat `-seed` and `-fp` over-counts; a breadth-first run writes every second but a simulation never writes, so "not written lately" does not mean "not running".
- **What does `-workers auto` do?** To pass it unchanged: both builds accept it and follow CPU limits.
- **How often does TLC report progress, and what happens when its stdout closes?** Progress every 60 seconds after a first one at about 3; the JVM ignores a closed stdout, so tlaup must stop TLC itself.
- **What encoding does TLC write?** The JVM's locale-derived one: `?` under a C locale, cp1252 on Windows. Setting `file.encoding`, `stdout.encoding` and `stderr.encoding` to UTF-8 fixes it everywhere, and without it the translator on v1.7.4 and Java 11 damaged non-ASCII text in the user's spec.
- **How do override classes load, and how do they fail?** To warn before a run. Most failures are silent (the TLA+ definition runs); v1.7.4 ignores the overrides property and loads only a class named `TLCOverrides`; broken classes give an exception message without the class name; a class built for a newer Java than the running one gives its own message.
- **Do both builds run on Java 11, and what is macOS's `/usr/bin/java`?** Both run on Java 11; the macOS `java` is a stub that picks the newest JDK itself, so its answer cannot be remembered.

## SANY, the translator and the REPL

- **What do SANY, the PlusCal translator and the REPL print, and what do they return?** To give them thin commands. SANY's errors name a module, not a file, and some have no location; semantic errors exit 0; the translator rewrites the `.tla` and writes `.old` and `.cfg`; the REPL exists on rolling builds only.
- **Where does standalone SANY look for modules, and does it matter where SANY and the translator start?** SANY honours `-DTLA-Library` and the classpath as TLC does but searches the working folder, not the spec's, so `tlaup sany` runs in the spec's folder; the translator writes beside the spec wherever it starts.

## Builds, upstream and GitHub

- **What identifies a build, and is there an official entry point?** The jar manifest's `X-Git-Revision` holds the full commit and `Build-TimeStamp` the build time (absent on v1.7.4), readable without Java, back to v1.5.6; the upstream launcher script is not merged, so there is none yet.
- **How do upstream's moving tags and assets race?** To check downloads safely. The tag and the asset move a few seconds to minutes apart; a mismatch between a tag's commit and the jar is normal right after a build.
- **In what order does GitHub list releases and tags?** Releases newest first, one page; tags by a name sort over two pages, which 0.8's one page of 30 overflowed.
- **Does GitHub publish a digest for each jar?** Yes for rolling builds, not for v1.7.4 and older.
- **Can old rolling builds be downloaded, or rebuilt?** No archive keeps them. Building from source with Ant works offline after a full clone, but the result never matches the published jar byte for byte.
- **Does anything else install TLC or report its results?** A nightly site with one moving jar, a small setup action and an asdf plugin; nothing that runs TLC or makes annotations.
- **What words do the TLA+ Examples use for results?** The manifest's words for exit codes 0 and 10 to 13, which tlaup's table of exit-code words follows.
- **Do CommunityModules releases follow TLC builds?** No: they record no TLC build, so a module jar cannot be matched to a TLC build by date.
- **How can downloads of tlaup be counted?** PyPI statistics and GitHub's counts work without new accounts.

## Libraries and CI

- **Which versions of Typer, Rich, `filelock`, Pydantic and the test libraries behave as tlaup relies on?** To set the dependency floors. Typer from 0.22 to 0.29 behaves alike (completion's private modules included); Rich from 13.8 has what the closed-pipe code needs; `filelock` from 4.2.1 re-checks a lock file removed under it and leaves other holders' files alone.
- **Does a JVM keep a lock it inherited after tlaup is killed, and can the JVM be made to end with tlaup?** Yes on Linux and macOS for the lock, not on Windows; a small Java agent watching tlaup's process id ends the JVM within about two seconds on all three, which is the lifeline. A checkpoint is not safe against a stop at the wrong moment, whatever stops TLC.
- **What do CI runners offer?** Temurin 11 on arm64 macOS, the newest Python, action releases to pin, and real recordings of GitHub's paging and rate limit.
