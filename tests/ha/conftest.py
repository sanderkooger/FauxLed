"""Fixtures for the tests of the Home Assistant integration."""

import pytest

# Imported before the harness can look for `custom_components` in a configuration of its own.
from custom_components.fauxled import fixture, runtime, self_test
from fakes import FakeTime, InlineExecutor


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this repository."""


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Keep what Home Assistant writes to its configuration out of this repository.

    The package for Python 3.13 does not ask for this, and has a directory of its own.
    """
    return hass_tmp_config_dir


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeTime:
    """Give FauxLed a clock that the test moves."""
    clock = FakeTime()
    monkeypatch.setattr(fixture, "monotonic", clock.monotonic)
    monkeypatch.setattr(runtime, "monotonic", clock.monotonic)
    monkeypatch.setattr(self_test, "monotonic", clock.monotonic)
    monkeypatch.setattr(fixture, "sleep", clock.sleep)
    monkeypatch.setattr(runtime, "sleep", clock.sleep)
    monkeypatch.setattr(runtime, "ThreadPoolExecutor", InlineExecutor)
    return clock
