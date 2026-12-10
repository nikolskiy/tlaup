"""`tlaup tool list [--installed]`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, NamedTuple

import typer

from tlaup.cmd.tool._shared import print_table

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tlaup.context import AppContext
    from tlaup.reporters.document import InstalledBuildDoc, ReleaseDoc, ToolListDocument
    from tlaup.ui import Ui
    from tlaup.versioning.remote import Release, Remote
    from tlaup.versioning.store import Build, ToolStore

HELP = (
    "List the TLA+ tools releases that have a jar.\n\n"
    "Newest first with rolling at the top, each followed by its installed builds."
)
INSTALLED_HELP = "List the installed builds only, without asking GitHub."
JSON_HELP = "Write the list as one JSON document on stdout instead of a table."

STALE = "GitHub could not be reached; the release list is the one cached earlier"
UNAVAILABLE = "GitHub could not be reached and no release list is cached; only the installed builds are listed"
NOTHING_INSTALLED = "no builds are installed"
PINNED = "✓"

AVAILABLE = "available"
INSTALLED = "installed"
UPDATE_AVAILABLE = "installed, update available"
NOT_UPSTREAM = "installed, not upstream"


class Row(NamedTuple):
    version: str
    build: str
    published: str
    status: str
    pinned: bool


def list_command(
    ctx: typer.Context,
    installed: bool = typer.Option(False, "--installed", help=INSTALLED_HELP),
    json_output: bool = typer.Option(False, "--json", help=JSON_HELP),
) -> None:
    app: AppContext = ctx.find_root().obj
    from tlaup.cmd.tool._shared import open_remote, open_store

    store = open_store(app)
    if json_output:
        remote = None if installed else open_remote(app)[1]
        list_json(store, remote, app.ui)
        return
    if installed:
        code = list_installed(store, app.ui)  # no settings, no request
    else:
        _, remote = open_remote(app)
        code = list_tools(store, remote, app.ui)
    if code:
        raise typer.Exit(code)


def list_installed(store: ToolStore, ui: Ui) -> int:
    """The installed builds, in store order, each as installed."""
    builds = store.builds()
    if not builds:
        ui.note(NOTHING_INSTALLED)
        return 0
    pinned = _pinned_id(store)
    _print(ui, [_build_row(build, builds, INSTALLED, pinned) for build in builds])
    return 0


def list_tools(store: ToolStore, remote: Remote, ui: Ui) -> int:
    """The releases with a jar in the version order, each followed by its installed builds, then those upstream
    dropped."""
    from tlaup.versioning.remote import Freshness

    releases, freshness = remote.releases()
    if freshness is Freshness.UNAVAILABLE:
        ui.warning(UNAVAILABLE)
        return list_installed(store, ui)
    if freshness is Freshness.STALE:
        ui.note(STALE)
    _print(ui, table_rows(releases, store.builds(), _pinned_id(store)))
    return 0


def list_json(store: ToolStore, remote: Remote | None, ui: Ui) -> None:
    """The list as one document: the releases with a jar and the installed builds, both in the table's order, each
    build with how it stands against upstream; with no remote, GitHub is not asked."""
    from tlaup.reporters.document import SCHEMA_VERSION, write_document
    from tlaup.versioning.remote import Freshness

    builds = store.builds()
    if not builds and remote is None:
        ui.note(NOTHING_INSTALLED)
    pinned = _pinned_id(store)
    document: ToolListDocument = {
        "schema": SCHEMA_VERSION,
        "command": "tool list",
        "release_list": "not-asked",
        "releases": [],
        "builds": [_build_doc(build, builds, pinned, None) for build in builds],
    }
    if remote is not None:
        releases, freshness = remote.releases()
        document["release_list"] = freshness.value  # the same four words
        if freshness is Freshness.UNAVAILABLE:
            ui.warning(UNAVAILABLE)
        else:
            if freshness is Freshness.STALE:
                ui.note(STALE)
            document["releases"], document["builds"] = _json_rows(releases, builds, pinned)
    write_document(ui.out.file, document)


def _json_rows(
    releases: Sequence[Release], builds: Sequence[Build], pinned: str | None
) -> tuple[list[ReleaseDoc], list[InstalledBuildDoc]]:
    """The releases and the builds in the order of `table_rows`."""
    from tlaup.versioning.install import same_as_published
    from tlaup.versioning.order import name_key

    listed = {release.tag for release in releases}
    with_jar: dict[str, Release] = {}
    for release in releases:
        if release.asset is not None:
            with_jar.setdefault(release.tag, release)
    by_name: dict[str, list[Build]] = {}
    for build in builds:
        by_name.setdefault(build.name, []).append(build)
    release_docs: list[ReleaseDoc] = []
    build_docs: list[InstalledBuildDoc] = []
    for name in sorted(set(with_jar) | (set(by_name) & listed), key=name_key):
        published = with_jar.get(name)
        installed = by_name.get(name, [])
        if published is not None:
            release_docs.append(
                {
                    "name": published.tag,
                    "published": published.asset.updated_at if published.asset else None,
                    "prerelease": published.prerelease,
                    "installed": any(same_as_published(build, published) for build in installed),
                }
            )
        for build in installed:
            same = published is not None and same_as_published(build, published)
            build_docs.append(_build_doc(build, builds, pinned, "same" if same else "differs"))
    build_docs.extend(_build_doc(build, builds, pinned, "not-listed") for build in builds if build.name not in listed)
    return release_docs, build_docs


def _build_doc(
    build: Build, every: Sequence[Build], pinned: str | None, upstream: Literal["same", "differs", "not-listed"] | None
) -> InstalledBuildDoc:
    from tlaup.cmd.tool._shared import printed

    return {
        "name": build.name,
        "build": printed(build, every),
        "commit": build.commit,
        "calver": build.calver,
        "published": build.source.asset_updated_at,
        "pinned": build.id == pinned,
        "upstream": upstream,
    }


def table_rows(releases: Sequence[Release], builds: Sequence[Build], pinned: str | None) -> list[Row]:
    """The rows of the table.

    A release row is ``available`` unless an installed build of its name is what upstream publishes; the newest
    installed build of a name is ``installed, update available`` when it is not; a build whose name upstream no
    longer lists is ``installed, not upstream``, last; every other installed build is ``installed``.
    """
    from tlaup.versioning.install import same_as_published
    from tlaup.versioning.order import name_key

    listed = {release.tag for release in releases}
    with_jar: dict[str, Release] = {}
    for release in releases:
        if release.asset is not None:
            with_jar.setdefault(release.tag, release)
    by_name: dict[str, list[Build]] = {}
    for build in builds:
        by_name.setdefault(build.name, []).append(build)  # store order: newest first within a name
    rows: list[Row] = []
    for name in sorted(set(with_jar) | (set(by_name) & listed), key=name_key):
        published = with_jar.get(name)
        installed = by_name.get(name, [])
        if published is not None:
            status = INSTALLED if any(same_as_published(build, published) for build in installed) else AVAILABLE
            rows.append(
                Row(published.tag, "", _date(published.asset.updated_at if published.asset else None), status, False)
            )
        for position, build in enumerate(installed):
            newer = position == 0 and published is not None and not same_as_published(build, published)
            rows.append(_build_row(build, builds, UPDATE_AVAILABLE if newer else INSTALLED, pinned))
    rows.extend(_build_row(build, builds, NOT_UPSTREAM, pinned) for build in builds if build.name not in listed)
    return rows


def _pinned_id(store: ToolStore) -> str | None:
    """The pinned build's id; a pin naming a missing build marks nothing here (``tool current`` says so)."""
    from tlaup.errors import PinnedBuildMissing

    try:
        build = store.pinned()
    except PinnedBuildMissing:
        return None
    return None if build is None else build.id


def _build_row(build: Build, every: Sequence[Build], status: str, pinned: str | None) -> Row:
    """An installed build: under Build the part of its printed form after ``@``, so ``NAME@BUILD`` finds exactly
    it, with the CalVer in brackets where it has one and the printed form does not already end in it."""
    from tlaup.cmd.tool._shared import printed

    shown = printed(build, every)
    part = shown.partition("@")[2]
    if build.calver is not None and not shown.endswith(build.calver):
        part = f"{part} ({build.calver})"
    return Row(build.name, part, _date(build.source.asset_updated_at), status, build.id == pinned)


def _date(timestamp: str | None) -> str:
    """The date of one of GitHub's times, ``2026-11-19T18:12:31Z``; nothing when there is none."""
    return "" if not timestamp else timestamp.split("T", maxsplit=1)[0]


def _print(ui: Ui, rows: Sequence[Row]) -> None:
    """The table on stdout."""
    from rich.table import Table

    table = Table()
    for header in ("Version", "Build", "Published", "Status"):
        table.add_column(header, no_wrap=True)
    table.add_column("Pinned", justify="center", no_wrap=True)
    for row in rows:
        table.add_row(row.version, row.build, row.published, row.status, PINNED if row.pinned else "")
    print_table(ui, table)
