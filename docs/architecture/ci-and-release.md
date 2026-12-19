# CI and release

How changes reach `main`, what CI checks, and how a release reaches PyPI. What each job runs is in [development](../contributing/development.md#ci), the branch flow in [development](../contributing/development.md#branches-and-pull-requests), and how to make a release in [releasing](../contributing/releasing.md); this page holds the shape and the reasons. Code: `.github/`, `scripts/`, `.pre-commit-config.yaml`, `pyproject.toml`.

## The shape

```text
branch push --> test.yml: lint, unit, lifeline, integration, integration-macos, build, release-check --> Test (the one required check)
            --> pull-request.yml: a draft pull request, if the branch has none
squash merge into main --> release.yml: is this version untagged?
                             no  --> done
                             yes --> build --> publish to PyPI --> tag vX.Y.Z and release page
                       --> archive-branch.yml: rename the branch to archive/<name>
```

- **One run per push, none for `main` or a pull request.** The push run reports `Test` on the head commit, which is what the ruleset on `main` matches. The ruleset requires the branch to be up to date with `main`, so the squash commit has the tested head's tree and is not run again. A `pull_request` trigger ran the same commit twice, and a run for a pull request the workflow's own bot opened waited for an approval. A pull request from a fork gets no run; its branch is pushed here to test it.
- **`Test` is one job that needs all the others** and fails unless each succeeded, with `if: always()`, because a skipped required check counts as passed. A new required job is added to its `needs`. `deps-newest` (the suite with every dependency at its newest allowed version) is deliberately not needed: it may be red on the day a dependency releases.
- **Real TLC on every push.** The integration tests run on Linux and macOS with Java 11 and 25 and the builds `v1.7.4` and `rolling`, eight cells, each jar installed by tlaup itself through a cache keyed by the jar's SHA-256 (for rolling, the digest GitHub publishes), so a new upstream build misses the cache. Linux runs its four cells in parallel; macOS runs all four sequentially in one `integration-macos` job after `lifeline`, because hosted macOS arm64 runners are capacity-constrained and GitHub abandons jobs queued past 15 minutes — keeping the workflow to at most two macOS runners at once (`unit` plus `lifeline`, then `unit` plus `integration-macos`) instead of six. The weekly run on `main` catches upstream changes between pushes.
- **Hygiene in every workflow**: `permissions: contents: read` at the top, more only per job; every action pinned by commit hash with its release in a comment, moved by Dependabot; `timeout-minutes` on every job; `uv sync --locked`; runs on a branch cancel the older one, runs on `main` never cancel a running one.
- **Pre-commit is the same everywhere**: the linters, `ruff format --check`, the checks against personal and machine data, and the test-writing rules run at commit and in the `lint` job; no tests run in a hook. Ruff's blind-except, naive-datetime and print rules are on; printing in `src/` goes through `ui`, and the two allowed blind excepts carry a reason.
- **Dependabot** opens one grouped pull request per ecosystem (Python packages, GitHub Actions), two weeks apart, because a merge sends every other open pull request back for a fresh run. The dependency floors follow its updates; there is no upper cap except Typer's, whose private completion modules tlaup uses.
- **Python versions at the edges.** Local development and the type and lint targets use 3.11, the lowest supported; CI runs 3.11 and the newest. `tests/unit/test_python_versions.py` keeps `.python-version`, the targets, `requires-python`, the classifiers and the CI matrix in agreement.
- **The README works on PyPI too**: every relative link in it is absolute, which a test checks.

## Releases

- **A release is a commit on `main` whose version has no `v*` tag.** Every merge into `main` runs `release.yml`, whose first job asks exactly that. So any pull request that changes the version is a release pull request, however it was made; `uv run poe release` is the usual way to make one.
- **Everything that can fail runs before the upload, and the tag comes last.** A `v*` tag cannot be moved or deleted, and PyPI never takes a version number twice. So the release is built and tested in its pull request, where a fix is one more push; it is uploaded by trusted publishing; and only then is the commit tagged, after checking that PyPI holds exactly this run's files by SHA-256. Every `v*` tag names the commit whose build is on PyPI.
- **The release check** (`scripts/release_check.py`, standard library only) runs in three places: in the release script before the push, as a job inside `Test`, and first in `release.yml`. It passes at once for a tagged version; for an untagged one it requires a version above every tag, the same version in `uv.lock`, a dated changelog section with nothing under Unreleased, and no such version on PyPI.
- **No approval before the upload.** The merge, which needs a green `Test`, is the go-ahead; the `pypi` environment deploys only from `main`. An approval would not stop a merge made with the maintainer's own login either. The cost is a rule for contributors in [AGENTS.md](../../AGENTS.md): no agent merges, releases or changes the version.
- **Recovering** is re-running failed jobs: `publish` skips files PyPI already has, and `tag-and-page` keeps a tag or page it already made on the same commit. While a release is merged but untagged, every commit on `main` is that release, so other work waits until it is finished.

## Rules that always hold

- Nothing reaches `main` except a squash-merged pull request whose `Test` passed, from a branch up to date with `main`; nobody bypasses the ruleset.
- Every `v*` tag is annotated and names a commit whose files are on PyPI.
- No workflow writes to the repository except the release's tag job and the two pull-request housekeeping workflows, each with only the permission it needs.
- CI uses no secret of its own: the jobs that ask GitHub use the workflow's own token, and publishing to PyPI is by trusted publishing.

## Considered and rejected

- **Tagging first, then building and uploading from the tag**: a failure after the tag needed a new version number.
- **A required reviewer on the `pypi` environment**: the same login that merges can approve, so it stopped no one, and it delayed every release.
- **A `pull_request` trigger beside the push trigger**: every commit of a pull request ran twice, and runs on bot-opened pull requests waited for approval.
- **Integration only on a schedule**: a pull request that breaks trace parsing against real TLC must fail. **Rolling cells allowed to fail**: nobody reads a job that is allowed to fail. **A wider Java matrix**: the oldest and newest supported, widened when a need shows.
- **A lowest-versions job**: useful, not needed while the floors are set by hand and follow Dependabot. **Testing every Python version from 3.11 up**: several jobs for a pure-Python tool whose risk is at the edges.
- **Separate Dependabot pull requests per dependency**: each merge would send the others back for a fresh run.

## Tests that prove it

- `tests/unit/scripts/`: the release check, the release script's questions and texts, preparing a release, and reading a changelog section, on files the tests write and with PyPI replaced.
- `tests/unit/test_python_versions.py`, `tests/unit/test_readme_links.py`: the Python versions agree; the README has no relative link.
- `scripts/check_wheel.py` (in `poe check-release`, run by the `build` job): the files in the wheel, and a fresh install that runs `tlaup --version`, `--help`, `tool dir` and `import tlaup_parse`.
- The workflows themselves are checked by the YAML hook and by running; the first run of each schedule shows whether it works.
