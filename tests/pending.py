"""A scenario tagged ``@pending`` is expected to fail until its work lands.

It is marked ``xfail(strict=True)``, so a pending scenario that starts passing fails the suite until its tag is
removed. Only a failed assertion or check in a When or Then step counts as the expected failure. Everything else
still fails: a step with no definition anywhere in the scenario (all steps are looked up before the first runs, since
pytest-bdd looks each one up only when it gets there), a Given that cannot set up, and any other error. So a pending
scenario is checked for parsing, for its vocabulary and for its fixtures.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd.scenario import get_step_function

if TYPE_CHECKING:
    from pytest_bdd.parser import Feature, Scenario, Step

PENDING = "pending"


class PendingScenarioError(Exception):
    """A pending scenario that cannot reach the check it waits on; not an expected failure."""


class StepUndefinedError(PendingScenarioError):
    def __init__(self, steps: list[Step]) -> None:
        lines = ", ".join(f"line {step.line_number}: {step.keyword} {step.name}" for step in steps)
        super().__init__(f"no step definition for {lines}")


class SetupFailedError(PendingScenarioError):
    def __init__(self, step: Step) -> None:
        super().__init__(f"a Given step could not set up: {step.keyword} {step.name}")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", f"{PENDING}: a scenario whose work has not landed; expected to fail")


@pytest.hookimpl(tryfirst=True)  # before pytest-bdd's own, which would only add a plain marker
def pytest_bdd_apply_tag(tag: str, function: Any) -> bool | None:
    if tag != PENDING:
        return None
    pytest.mark.pending(function)
    marker = pytest.mark.xfail(
        strict=True,
        raises=(AssertionError, pytest.fail.Exception),
        reason="pending: the scenario's work has not landed",
    )
    marker(function)
    return True


def pytest_bdd_before_scenario(request: pytest.FixtureRequest, feature: Feature, scenario: Scenario) -> None:
    if request.node.get_closest_marker(PENDING) is None:
        return
    missing = [step for step in scenario.steps if get_step_function(request=request, step=step) is None]
    if missing:
        raise StepUndefinedError(missing)


def pytest_bdd_step_error(
    request: pytest.FixtureRequest, feature: Feature, scenario: Scenario, step: Step, exception: Exception
) -> None:
    if request.node.get_closest_marker(PENDING) is not None and step.type == "given":
        raise SetupFailedError(step) from exception
