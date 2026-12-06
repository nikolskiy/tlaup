# Tools store and downloads

How tlaup keeps `tla2tools.jar` builds, how it looks them up on GitHub, and how install, upgrade, uninstall and pin change the store without a lock held across the network. The concurrent part was specified in TLA+ first; [specs/README.md](../../specs/README.md) says what was checked and found. Code: `src/tlaup/versioning/`. The version syntax users type is in the [questions and answers](../why.md).

## The store on disk

```text
<cache>/tool/
    .lock                   the store lock; held by every mutation, never by a reader
    pin                     one line: a build id
    <build-id>/
        tla2tools.jar
        build.json          {"schema": 1, name, commit, calver, sha256, size, prerelease, source, capabilities, ...}
    .tmp/
        <random>/           one download in progress, or one build on its way out
        <random>.lock       held by the tlaup that owns that folder
```

- **The store is the only code that composes or parses a folder name.** A build id is opaque outside it; everything else reads `build.json`, which has a schema version and one writer. There is no index file beside the folders, so there is nothing to get out of step after a crash.
- **A build is a name and its bytes.** The store identifies a build by its name (`v1.7.4`, `rolling`) and its SHA-256. `rolling` and `v1.8.0` holding the same jar are two builds; installing one never satisfies a request for the other. Two upstream builds of one moving tag live side by side.
- **Identity comes from the jar, not from the release.** The commit is the jar manifest's `X-Git-Revision`, the build time its `Build-TimeStamp`, written as a CalVer in UTC; what a build can do (its capabilities) follows from the jar: whether it holds the REPL, and whether it has a build time, which every rolling build has and v1.7.4 lacks. No Java is started to ask, and tlaup never states a commit it did not read from a jar.
- **Every change is a rename.** A download goes into its own folder under `.tmp/` and is moved into place in one rename; a removal is one rename into `.tmp/` and then a delete there. The pin is written to a temporary file and renamed over the old one. So a reader never sees half a build.
- **Downloads happen outside the store lock;** the lock is taken only to move a verified build into place and to write the pin. Each `.tmp/` folder has its own lock file beside it, held by its owner, so the next mutation's cleanup removes only folders whose owner is gone, whatever their age.
- **What a mutation decides on is read under the lock**: whether the name is installed, what is pinned, whether the build to pin still exists. What is read before the lock decides only whether to download. The TLA+ spec found that reading earlier lets two installs replace each other's pin, an uninstall leave the pin on a build it removed, and `pin` write a build that was just removed.

## Looking upstream

- **Only releases are read**, never tags: releases are the list of what can be downloaded, in one request today. `stable` is the highest version number among releases that are not prereleases, not drafts, and have the jar; with none it is an error, never the first entry. `rolling` sorts above every numbered version, and builds of one name sort by build time.
- **Install and upgrade always ask fresh.** Only `tool list` uses the cached release list: one file per request address under `<cache>/remote/`, with its fetch time, used for an hour and kept as it came back. Offline, `tool list` shows the old list marked as cached, or the installed builds alone.
- **Verifying a download.** The body is streamed and hashed, reading stops one byte past the release's size, the length is checked against `Content-Length` and the release, and GitHub's `sha256:` digest is compared where the release has one. On a mismatch tlaup waits two seconds, fetches the release again and retries once, because upstream replaces an asset by deleting and uploading, a gap of a few seconds. Then the file must be a TLA+ tools jar (a proxy's HTML page fails here). An installed build is untouched until its replacement is verified; `--force` repairs in place by renaming over it.
- **The GitHub client** follows redirects itself, refusing any that is not `https`; retries a connection error, a timeout or a 5xx answer three times with waits of one and two seconds through an injected sleep; reports a used-up rate limit at once, with the reset time; and follows `rel="next"` pages only on the same host, at most 50. Every decision about an address is made on the address the HTTP library will actually connect to, not the string as it arrived. The token (`GH_TOKEN`, else `GITHUB_TOKEN`) is added per request and only for `api.github.com` and hosts the user lists in `tool.token_hosts`, so a jar download from `github.com` and its storage redirect carry none. `~/.netrc` is never used, since the HTTP library would otherwise replace the token with its credentials. Query strings never leave the client: errors, notes, `build.json` and debug lines cut addresses at the `?`. TLS uses the operating system's trust store.

## The commands' rules

- **install**: "already installed" means the same name and the same bytes as what upstream publishes now; otherwise it downloads, and a moving tag that published new bytes is added as a second build of the name; `install` never removes a build. The first build installed is pinned; later installs never move a pin. If GitHub cannot be asked and the name is installed, the command succeeds and says it could not check.
- **upgrade** compares the newest installed build of a name with the published one, by SHA-256 where GitHub gives a digest, else by upload time and size. A new build replaces that one build and takes the pin if it held it; older builds of the name stay. A build spec is a usage error: a build does not move.
- **uninstall** resolves every argument before removing anything and removes with no short circuit. Removing the pinned build clears the pin; the pin never moves to another build as a side effect. Naming a version is the confirmation; several builds of one name are asked about on a terminal, and removed together with `--yes` or without a terminal.
- **pin** asks which build only on a terminal; otherwise several matches are a usage error listing them.
- **The first run.** With nothing installed, a run of `tlc`, `sany`, `pcal` or `repl` asks once whether to install the stable or the rolling build (or takes `--auto-install` or `TLAUP_AUTO_INSTALL`), after the spec has been checked. With builds installed but none pinned it is an error naming them, not a question. `--show-command` never asks or installs.
- **A pin naming a removed build** (left by an uninstall killed between its two steps) is reported as such, and counts as nothing pinned, so the next install pins.

## Considered and rejected

- **A database file or one JSON index**: a second source of truth beside the folders, needing repair logic after a crash. **Symlinks for the pin**: the plain file works everywhere.
- **Comparing the jar's commit with the commit the tag points at**: the tag and the asset move at different moments upstream, so every install in the minutes after an upstream build would fail. The size and digest check against the release just fetched protects against a wrong download; a commit the user typed is still compared.
- **Starting Java to ask the jar its version**: needs Java at install time, and is how 0.8 wrote empty versions into its metadata.
- **Reading tags to show the remote commit in `tool list`**: more requests, to show a number that may not match the jar. **`/releases/latest` for stable**: one release, chosen by a maintainer's flag.
- **The HTTP library's own redirect following, checked afterwards**: the request to the unencrypted address has already been made. **The library's retry adapter**: sleeps on its own clock, which tests cannot replace. **Reading the token through `gh`**: starts a process and couples tlaup to it.
- **Moving the pin to another build when the pinned one is uninstalled**: would change which TLC runs as a side effect of a removal.
- **Clearing the pin before removing the pinned build**: also safe, but a killed uninstall then leaves a build that nothing pins instead of a pin that names nothing; the order kept is remove, then clear, and the dangling pin is reported.
- **Discarding a download whenever any build has the same SHA-256**: makes a name un-installable while another name holds the same jar. **Skipping the request when the name is installed**: wrong for tags that move, and tlaup has no table of which do. **Failing when GitHub cannot be asked and the build is installed**: an offline machine would fail a command whose purpose is already met.
- **A general `--yes` for the first-run question**: it does not say which build. **Asking before the spec is checked**: a typo in the spec name would lead to a question and a download first.

## Tests that prove it

- `tests/unit/versioning/test_store.py`: folders, `build.json`, the pin, renames, the lock, `.tmp/` cleanup, on real files.
- `tests/unit/versioning/test_install.py`, `test_install_concurrent.py`: install, upgrade, uninstall and pin case by case, two installs at once, a failed download leaving nothing behind.
- `tests/unit/versioning/test_download.py`, `test_jarinfo.py`: the verification steps and their failures; identity read from the jar.
- `tests/unit/versioning/test_github.py`, `test_github_retry.py`, `test_redact.py`: the address and token rules, netrc, redirects, retries and the rate limit, and that no token or query string leaks.
- `tests/unit/versioning/test_remote.py`, `test_order.py`, `test_spec.py`, `test_format_build*.py`: the release list and its cache, the version order, the version syntax, and that every printed form finds exactly its build.
- `tests/unit/versioning/test_first_run.py`, `tests/features/first_run.feature`: the first-run question and its order in the preflight.
- `tests/stateful/test_tool_store.py`: the TLA+ spec of the store as a state machine against the real code, and replays of its counterexamples.
- `tests/features/tool_*.feature`: the commands end to end against recorded GitHub answers in `tests/recordings/github/`, whose README says what each recording is.
