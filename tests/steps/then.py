"""The Then steps; each wraps a method of ``Scenario``.

The result steps speak about the last run; the fakes' steps read the whole log of the scenario.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, cast

from pytest_bdd import parsers, then

from tests.steps import _modules, _signals, _store, _terminal
from tests.steps._scenario import fail

if TYPE_CHECKING:
    from tests.fakes.control import Tool
    from tests.steps._scenario import Scenario

STREAM = r"(?P<stream>stdout|stderr)"
TOOL = r"(?P<tool>java|javac|git|the editor)"


def _tool(name: str) -> Tool:
    return cast("Tool", "editor" if name == "the editor" else name)


# Then: the result


@then(parsers.re(r"the exit code is (?P<code>\d+)"), converters={"code": int})
def the_exit_code_is(scenario: Scenario, code: int) -> None:
    scenario.check_exit_code(code)


@then(parsers.re(rf'{STREAM} contains "(?P<text>.*)"'))
def stream_contains(scenario: Scenario, stream: str, text: str) -> None:
    scenario.check_contains(stream, text)


@then(parsers.re(rf'{STREAM} contains "(?P<text>.*)" (?P<times>\d+) times'), converters={"times": int})
def stream_contains_times(scenario: Scenario, stream: str, text: str, times: int) -> None:
    scenario.check_contains(stream, text, times)


@then(parsers.re(rf'{STREAM} does not contain "(?P<text>.*)"'))
def stream_does_not_contain(scenario: Scenario, stream: str, text: str) -> None:
    scenario.check_not_contains(stream, text)


@then(parsers.re(rf'{STREAM} is exactly "(?P<text>.*)"'))
def stream_is_exactly(scenario: Scenario, stream: str, text: str) -> None:
    # "{tools}/<version>/tla2tools.jar" naming one installed build is that build's jar, whose folder name holds
    # its digest (as the read-only folder step reads "{tools}/<version>").
    scenario.check_exactly(stream, _store.build_jar(scenario, text) or text)


@then(parsers.re(rf"{STREAM} is empty"))
def stream_is_empty(scenario: Scenario, stream: str) -> None:
    scenario.check_empty(stream)


@then(parsers.re(rf'{STREAM} matches the expected file "(?P<name>[^"]+)"'))
def stream_matches_the_expected_file(scenario: Scenario, stream: str, name: str) -> None:
    scenario.check_matches(scenario.stream(stream), name)


# Then: files and the cache


@then(parsers.re(r'the file "(?P<path>[^"]+)" exists'))
def the_file_exists(scenario: Scenario, path: str) -> None:
    scenario.check_file(path, exists=True)


@then(parsers.re(r'the file "(?P<path>[^"]+)" does not exist'))
def the_file_does_not_exist(scenario: Scenario, path: str) -> None:
    scenario.check_file(path, exists=False)


@then(parsers.re(r'the file "(?P<path>[^"]+)" contains "(?P<text>.*)"'))
def the_file_contains(scenario: Scenario, path: str, text: str) -> None:
    scenario.check_file_contains(path, text)


@then(parsers.re(r'the file "(?P<path>[^"]+)" matches the expected file "(?P<name>[^"]+)"'))
def the_file_matches_the_expected_file(scenario: Scenario, path: str, name: str) -> None:
    scenario.check_matches(scenario.file_text(path), name)


@then(parsers.re(r"the config file is unchanged"))
def the_config_file_is_unchanged(scenario: Scenario) -> None:
    scenario.check_config_unchanged()


@then(parsers.re(r"the cache holds no run folders"))
def the_cache_holds_no_run_folders(scenario: Scenario) -> None:
    scenario.check_run_folders(0)


@then(parsers.re(r"the cache holds (?P<count>\d+) run folders?"), converters={"count": int})
def the_cache_holds_run_folders(scenario: Scenario, count: int) -> None:
    scenario.check_run_folders(count)


@then(parsers.re(r"the cache holds no lock files"))
def the_cache_holds_no_lock_files(scenario: Scenario) -> None:
    scenario.check_no_lock_files()


# Then: the fakes


@then(parsers.re(rf"{TOOL} was started (?P<times>\d+) times?"), converters={"times": int})
def tool_was_started_times(scenario: Scenario, tool: str, times: int) -> None:
    scenario.check_started(_tool(tool), times)


@then(parsers.re(rf"{TOOL} was not started"))
def tool_was_not_started(scenario: Scenario, tool: str) -> None:
    scenario.check_started(_tool(tool), 0)


@then(parsers.re(rf'{TOOL} was started with "(?P<argument>.*)"'))
def tool_was_started_with(scenario: Scenario, tool: str, argument: str) -> None:
    scenario.check_started_with(_tool(tool), argument, present=True)


@then(parsers.re(rf'{TOOL} was started without "(?P<argument>.*)"'))
def tool_was_started_without(scenario: Scenario, tool: str, argument: str) -> None:
    scenario.check_started_with(_tool(tool), argument, present=False)


@then(parsers.re(r'java ran "(?P<main>[^"]+)" (?P<times>\d+) times?'), converters={"times": int})
def java_ran_times(scenario: Scenario, main: str, times: int) -> None:
    scenario.check_ran(main, times)


@then(parsers.re(r'java did not run "(?P<main>[^"]+)"'))
def java_did_not_run(scenario: Scenario, main: str) -> None:
    scenario.check_ran(main, 0)


@then(parsers.re(r'java was started in the folder "(?P<path>[^"]+)"'))
def java_was_started_in_the_folder(scenario: Scenario, path: str) -> None:
    scenario.check_started_in(path)


@then(parsers.re(r"java ran from JAVA_HOME"))
def java_ran_from_java_home(scenario: Scenario) -> None:
    scenario.check_ran_from_java_home()


@then(parsers.re(r"java ran from PATH"))
def java_ran_from_path(scenario: Scenario) -> None:
    scenario.check_ran_from_path()


@then(parsers.re(r'the java command matches the expected file "(?P<name>[^"]+)"'))
def the_java_command_matches_the_expected_file(scenario: Scenario, name: str) -> None:
    scenario.check_matches(scenario.java_command(), name)


@then(parsers.re(r"the java process has exited"))
def the_java_process_has_exited(scenario: Scenario) -> None:
    scenario.check_java_exited()


# Then: the terminal


@then(parsers.re(r'the terminal contains "(?P<text>.*)"'))
def the_terminal_contains(scenario: Scenario, text: str) -> None:
    _terminal.check_terminal_contains(scenario, text)


@then(parsers.re(r'the terminal does not contain "(?P<text>.*)"'))
def the_terminal_does_not_contain(scenario: Scenario, text: str) -> None:
    _terminal.check_terminal_not_contains(scenario, text)


@then(parsers.re(r"the terminal showed the layout"))
def the_terminal_showed_the_layout(scenario: Scenario) -> None:
    _terminal.check_showed_the_layout(scenario)


@then(parsers.re(r'the last layout frame contains "(?P<text>.*)"'))
def the_last_layout_frame_contains(scenario: Scenario, text: str) -> None:
    _terminal.check_last_frame_contains(scenario, text)


@then(parsers.re(r"the terminal stayed on the main screen"))
def the_terminal_stayed_on_the_main_screen(scenario: Scenario) -> None:
    _terminal.check_stayed_on_the_main_screen(scenario)


@then(parsers.re(r'the terminal ends with the expected file "(?P<name>[^"]+)"'))
def the_terminal_ends_with_the_expected_file(scenario: Scenario, name: str) -> None:
    scenario.check_matches(_terminal.terminal_end(scenario), name)


# Then: the store


@then(parsers.re(r'the pinned build is "(?P<spec>[^"]+)"'))
def the_pinned_build_is(scenario: Scenario, spec: str) -> None:
    _store.check_pinned(scenario, spec)


@then(parsers.re(r"no build is pinned"))
def no_build_is_pinned(scenario: Scenario) -> None:
    _store.check_nothing_pinned(scenario)


@then(parsers.re(r"the installed builds are:"))
def the_installed_builds_are(scenario: Scenario, datatable: list[list[str]]) -> None:
    _store.check_installed(scenario, datatable)


@then(parsers.re(r"the registered modules are:"))
def the_registered_modules_are(scenario: Scenario, datatable: list[list[str]]) -> None:
    _modules.check_registered(scenario, datatable)


# Then: GitHub (the last run only)


@then(
    parsers.re(r"(?P<count>\d+) request(?:s|\(s\))? (?:was|were) sent to GitHub"),
    converters={"count": int},
)
def requests_were_sent_to_github(scenario: Scenario, count: int) -> None:
    _store.check_requests(scenario, count)


@then(
    parsers.re(r"(?P<count>\d+) jar download(?:s|\(s\))? (?:was|were) made"),
    converters={"count": int},
)
def jar_downloads_were_made(scenario: Scenario, count: int) -> None:
    _store.check_downloads(scenario, count)


@then(parsers.re(r'no request carried a token to "(?P<host>[^"]+)"'))
def no_request_carried_a_token_to(scenario: Scenario, host: str) -> None:
    _store.check_no_token_to(scenario, host)


# Then: the signals java received and its process group (reasons in _signals.py)


@then(parsers.re(r"java received (?P<names>SIG[A-Z]+(?:, then SIG[A-Z]+)*)"))
def java_received(scenario: Scenario, names: str) -> None:
    _signals.check_received(scenario, names)


@then(parsers.re(r"java received no signal"))
def java_received_no_signal(scenario: Scenario) -> None:
    _signals.check_no_signal(scenario)


@then(parsers.re(r"java ran in its own process group"))
def java_ran_in_its_own_process_group(scenario: Scenario) -> None:
    _signals.check_group(scenario, own=True)


@then(parsers.re(r"java ran in tlaup's process group"))
def java_ran_in_tlaups_process_group(scenario: Scenario) -> None:
    _signals.check_group(scenario, own=False)


# Then: a JSON document on stdout, compared by value, so its layout (indentation, key order) is not what a
# scenario states


def _document(scenario: Scenario) -> Any:
    text = scenario.stream("stdout")
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        fail(f"stdout is not one JSON document ({error}):\n{text}")


def _canonical(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


@then(parsers.re(r'stdout is the JSON of the expected file "(?P<name>[^"]+)"'))
def stdout_is_the_json_of_the_expected_file(scenario: Scenario, name: str) -> None:
    actual = _document(scenario)
    expected = scenario.expected_dir / name
    if expected.exists() and json.loads(expected.read_text(encoding="utf-8")) == actual:
        return
    scenario.check_matches(_canonical(actual), name)  # the diff, or the file written with --update-expected


def _at(document: Any, key: str) -> Any:
    """``errors.0.kind``: object keys and list indexes, separated by dots."""
    value = document
    for part in key.split("."):
        if isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        elif isinstance(value, dict) and part in value:
            value = value[part]
        else:
            fail(f"the document has no {key!r}: {part!r} is missing")
    return value


@then(parsers.re(r'the JSON on stdout has "(?P<key>[^"]+)" equal to (?P<literal>.+)'))
def the_json_on_stdout_has_equal_to(scenario: Scenario, key: str, literal: str) -> None:
    wanted = json.loads(literal)
    if isinstance(wanted, str):
        # "{tools}/<version>/tla2tools.jar" naming one installed build is that build's jar, as in the stream steps.
        wanted = _store.build_jar(scenario, wanted) or scenario.expand(wanted)
    actual = _at(_document(scenario), key)
    if actual != wanted:
        fail(f"{key} is {json.dumps(actual)}, not {json.dumps(wanted)}")
