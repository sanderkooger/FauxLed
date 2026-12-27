"""The examples in the documentation work as they are written."""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from homeassistant.components.recorder import CONFIG_SCHEMA as RECORDER_SCHEMA
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from fakes import SELF_TEST, FakeLight, FakeTime, add_strip
from harness import async_capture_events

ROOT = Path(__file__).parents[2]
ATTRIBUTES = {"effect", "color_temp_kelvin", "palette", "speed", "master_speed", "intensity"}
ATTRIBUTES |= {"seconds_per_spot", "direction"}
ATTRIBUTES |= {f"{kind}{number}" for kind in ("custom", "check") for number in (1, 2, 3)}


def examples() -> list[Any]:
    """Return every YAML example in the README and the guide."""
    found = []
    for name in ("README.md", "docs/guide.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for number, example in enumerate(re.findall(r"```yaml\n(.*?)```", text, re.DOTALL), 1):
            found.append(pytest.param(yaml.safe_load(example), id=f"{name}-{number}"))
    return found


@pytest.mark.parametrize("example", examples())
async def test_the_example_works(
    hass: HomeAssistant, clock: FakeTime, example: dict[str, Any] | list[dict[str, Any]]
) -> None:
    if "recorder" in example:
        assert RECORDER_SCHEMA(example)
        # The history of the lights is only half of it: every command is an event as well.
        excluded = example["recorder"]["exclude"]
        assert excluded["entities"]
        assert excluded["event_types"] == ["call_service"]
        return
    if isinstance(example, list):
        example = {"alias": "The actions by themselves", "triggers": [], "actions": example}
    await add_strip(hass, FakeLight("a", clock), FakeLight("b", clock, modes=("color_temp",)))
    if example.get("type") == "custom:fauxled-card":
        # tests/js has the card itself use these examples.
        assert hass.states.get(example["entity"]) is not None
        return
    changes = async_capture_events(hass, "state_changed")

    assert await async_setup_component(hass, "automation", {"automation": example})
    (automation,) = hass.states.async_all("automation")
    assert automation.state == "on"  # it would be unavailable with a mistake in it
    run = {"entity_id": automation.entity_id}
    running = hass.async_create_task(
        hass.services.async_call("automation", "trigger", run, blocking=True)
    )
    await clock.passes(SELF_TEST)
    assert running.done()
    await running
    await hass.services.async_call("automation", "turn_off", run, blocking=True)

    asked: dict[str, Any] = {}
    for action in example["actions"]:
        asked |= action.get("data", {})
        if action["action"] == "select.select_option":
            chosen = (action["target"]["entity_id"], action["data"]["option"])
            states = [(e.data["entity_id"], e.data["new_state"].state) for e in changes]
            assert chosen in states
        if action["action"] == "number.set_value":
            number = hass.states.get(action["target"]["entity_id"])
            assert float(number.state) == action["data"]["value"]
    shown = hass.states.get("light.shelf").attributes
    checked = asked.keys() & ATTRIBUTES
    assert {key: shown[key] for key in checked} == {key: asked[key] for key in checked}
    colors = {f"color{number}": color for number, color in enumerate(shown["colors"], 1)}
    assert {key: colors[key] for key in asked.keys() & colors} == {
        key: asked[key] for key in asked.keys() & colors
    }
    if "entries" in asked:
        for entry, wanted in zip(shown["playlist"], asked["entries"], strict=True):
            assert entry.items() >= {k: v for k, v in wanted.items() if k != "duration"}.items()
