"""The names of effects in Home Assistant (ADR 0020).

Automations, scripts and scenes have the names from before WLED's effects got their prefix. Each of
those has to work in every place where somebody can name an effect. What the strip says itself has
the new ones.
"""

import json
import re
from itertools import batched
from pathlib import Path
from typing import Any

import pytest
import yaml
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component
from old_names import NAMES

from fakes import FakeLight, FakeTime, add_strip, call
from fauxled.catalogue import CATALOGUE
from fauxled.natives import NATIVES
from harness import MockConfigEntry, mock_restore_cache_with_extra_data

ROOT = Path(__file__).parents[2]
OLD, NEW = [old for _, old, _ in NAMES], [new for _, _, new in NAMES]
SERVICES = ROOT / "custom_components/fauxled/services.yaml"

# What version 0.3.0 said and saved while it played its own playlist.
STATE_OF_0_3_0 = {
    "effect": "Rainbow",
    "brightness": 77,
    "color_mode": "brightness",
    "supported_color_modes": ["rgb"],
    "playlist": [
        {"effect": "Aurora", "duration": 4.0, "palette": "Ocean", "speed": 200},
        {"effect": "Solid", "duration": 1.0, "color1": [255, 0, 0]},
        {"effect": "Rainbow", "duration": 30.0, "intensity": 7, "check1": True},
    ],
    "playlist_entry": 3,
    "supported_features": 36,
}
SAVED_BY_0_3_0 = {
    "on": True,
    "brightness": 77,
    "strip": {
        "effect": "FX_MODE_RAINBOW_CYCLE",
        **{"speed": 128, "intensity": 7, "custom1": 128, "custom2": 128, "custom3": 16},
        **{"check1": True, "check2": False, "check3": False, "palette": 0},
        **{"color1": [255, 160, 0], "color2": [0, 0, 0], "color3": [0, 0, 0]},
        **{"master_speed": 1.0, "seed": 2772917219, "effect_ms": 1000.0, "strip_ms": 6000.0},
        **{"before": [[255, 0, 0]], "changed_ms": 5000.0, "memory": None},
        "playlist": {
            "entries": [
                {"effect": "FX_MODE_AURORA", "ms": 4000, "palette": 9, "speed": 200},
                {"effect": "FX_MODE_STATIC", "ms": 1000, "color1": [255, 0, 0]},
                {"effect": "FX_MODE_RAINBOW_CYCLE", "ms": 30000, "intensity": 7, "check1": True},
            ],
            **{"repeat": 2, "crossfade_ms": 500.0, "entry": 2, "entry_ms": 1000.0},
        },
    },
}


def attribute(hass: HomeAssistant, name: str) -> Any:
    return hass.states.get("light.shelf").attributes.get(name)


async def add_shelf(hass: HomeAssistant, clock: FakeTime) -> Any:
    """Set up a strip, switch it on and return its runtime."""
    entry = await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")
    return entry.runtime_data


def in_the_guide(kind: str, words: str) -> str:
    """Return the only example of this kind in the guide that has these words."""
    guide = (ROOT / "docs/guide.md").read_text(encoding="utf-8")
    (found,) = (text for text in re.findall(rf"```{kind}\n(.*?)```", guide, re.S) if words in text)
    return str(found)


# --- what people see ------------------------------------------------------------------------------


async def test_the_list_has_the_new_names_only(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    names = attribute(hass, "effect_list")

    assert names == ["Solid", *(spec.name for spec in NATIVES.values()), *NEW[1:]]
    assert not {*OLD[1:]} & {*names}


def test_the_examples_of_the_services_are_names_that_people_see() -> None:
    services = yaml.safe_load(SERVICES.read_text(encoding="utf-8"))
    entries = json.loads(services["start_playlist"]["fields"]["entries"]["example"])
    examples = [
        services["set_effect"]["fields"]["effect"]["example"],
        *json.loads(services["self_test"]["fields"]["effects"]["example"]),
        *(entry["effect"] for entry in entries),
    ]

    assert len(examples) == 5
    assert {*examples} <= {spec.name for spec in CATALOGUE.values()}


# --- every old name, wherever an effect is named --------------------------------------------------


@pytest.mark.parametrize("service", ["light.turn_on", "fauxled.set_effect"])
async def test_an_effect_can_be_chosen_by_every_old_name(
    hass: HomeAssistant, clock: FakeTime, service: str
) -> None:
    runtime = await add_shelf(hass, clock)
    await call(hass, "light.turn_on", effect="Runner")  # none of them, not even Solid

    for code, old, new in NAMES:
        for name in (old, new, old.lower(), new.upper()):
            await call(hass, service, effect=name)

            assert (runtime.look["effect"], attribute(hass, "effect")) == (code, new)


async def test_a_playlist_can_have_every_old_name(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_shelf(hass, clock)

    for some in batched(NAMES, 100, strict=False):  # as many as a playlist can have
        entries = [{"effect": old, "duration": 1} for _, old, _ in some]
        await call(hass, "fauxled.start_playlist", entries=entries)

        assert [entry["effect"] for entry in attribute(hass, "playlist")] == [n for _, _, n in some]
        assert attribute(hass, "effect") == some[0][2]


async def test_the_self_test_can_play_every_old_name(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_shelf(hass, clock)
    data = {"entity_id": "light.shelf", "effects": [*OLD, *NEW], "duration": 1}

    testing = hass.async_create_task(
        hass.services.async_call("fauxled", "self_test", data, blocking=True, return_response=True)
    )
    await clock.passes(2 * len(OLD))

    report = testing.result()["light.shelf"]
    assert report["effects"] == dict.fromkeys(NEW, True)  # each of them once


async def test_a_scene_can_have_every_old_name(hass: HomeAssistant, clock: FakeTime) -> None:
    assert await async_setup_component(hass, "scene", {})
    runtime = await add_shelf(hass, clock)
    await call(hass, "light.turn_on", effect="Runner")

    for code, old, new in NAMES:
        look = {"state": "on", "effect": old, "brightness": 77}
        await hass.services.async_call(
            "scene", "apply", {"entities": {"light.shelf": look}}, blocking=True
        )

        assert (runtime.look["effect"], attribute(hass, "effect")) == (code, new)


async def test_a_light_group_hands_on_old_names(hass: HomeAssistant, clock: FakeTime) -> None:
    runtime = await add_shelf(hass, clock)
    options = {"group_type": "light", "name": "Corner", "entities": ["light.shelf"]}
    group = MockConfigEntry(
        domain="group", title="Corner", options={**options, "hide_members": False, "all": False}
    )
    group.add_to_hass(hass)
    assert await hass.config_entries.async_setup(group.entry_id)
    await hass.async_block_till_done()

    for code, old, new in (NAMES[2], NAMES[-1]):
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": "light.corner", "effect": old}, blocking=True
        )
        await hass.async_block_till_done()

        corner = hass.states.get("light.corner").attributes
        assert (runtime.look["effect"], corner["effect"]) == (code, new)
    # It sorts the names, and the prefix still keeps WLED's effects together.
    names = corner["effect_list"]
    first = names.index(NEW[1])
    assert names == sorted(names)
    assert names[first : first + len(NEW) - 1] == sorted(NEW[1:])


async def test_a_scene_from_before_the_update_does_not_start_its_effect_again(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    # Home Assistant compares the names, finds that they differ, and switches the strip on again.
    look = {"state": "on", "effect": "Rainbow", "brightness": 77}
    scene = {"name": "Evening", "entities": {"light.shelf": look}}
    runtime = await add_shelf(hass, clock)
    assert await async_setup_component(hass, "scene", {"scene": [scene]})
    await hass.async_block_till_done()
    evening = {"entity_id": "scene.evening"}
    await hass.services.async_call("scene", "turn_on", evening, blocking=True)
    await clock.passes(5)
    assert attribute(hass, "effect") == "L-Rainbow"
    begun = runtime.saved["strip"]["effect_ms"]

    await hass.services.async_call("scene", "turn_on", evening, blocking=True)
    await clock.passes(1)

    assert runtime.saved["strip"]["effect_ms"] == pytest.approx(begun + 1000, abs=150)


# --- the first start after the update -------------------------------------------------------------


async def test_what_0_3_0_saved_goes_on(hass: HomeAssistant, clock: FakeTime) -> None:
    before = State("light.shelf", "on", STATE_OF_0_3_0)
    mock_restore_cache_with_extra_data(hass, [(before, SAVED_BY_0_3_0)])

    await add_strip(hass, FakeLight("a", clock))

    look = [attribute(hass, name) for name in ("effect", "brightness", "intensity", "check1")]
    assert look == ["L-Rainbow", 77, 7, True]
    renamed = [
        entry | {"effect": new}
        for entry, new in zip(
            STATE_OF_0_3_0["playlist"], ("L-Aurora", "Solid", "L-Rainbow"), strict=True
        )
    ]
    assert attribute(hass, "playlist") == renamed
    assert attribute(hass, "playlist_entry") == 3
    await clock.passes(29.5)
    assert (attribute(hass, "effect"), attribute(hass, "palette")) == ("L-Aurora", "Ocean")
    # And the user can give it back what it said before.
    await call(hass, "fauxled.start_playlist", entries=STATE_OF_0_3_0["playlist"])
    assert attribute(hass, "playlist") == renamed


async def test_a_saved_strip_can_have_every_old_name(hass: HomeAssistant, clock: FakeTime) -> None:
    runtime = await add_shelf(hass, clock)

    for code, old, _ in NAMES:
        look = {"effect": old, "playlist": {"entries": [{"effect": old, "ms": 1000}]}}
        await runtime.async_restore({"on": True, "brightness": 77, "strip": look})

        assert runtime.look["effect"] == runtime.look["playlist"]["entries"][0]["effect"] == code


# --- what an old name cannot do -------------------------------------------------------------------


async def test_whoever_compares_the_effect_has_to_know_its_new_name(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_shelf(hass, clock)
    await call(hass, "light.turn_on", effect="Aurora")

    def says(template: str) -> bool:
        answer: bool = Template(f"{{{{ {template} }}}}", hass).async_render()
        return answer

    assert not says("is_state_attr('light.shelf', 'effect', 'Aurora')")
    assert says("is_state_attr('light.shelf', 'effect', 'L-Aurora')")


@pytest.mark.parametrize(("effect", "is_wleds"), [("Aurora", True), ("Aurora (native)", False)])
async def test_the_guide_says_how_to_compare_the_effect(
    hass: HomeAssistant, clock: FakeTime, effect: str, is_wleds: bool
) -> None:
    automation = yaml.safe_load(in_the_guide("yaml", "attribute: effect"))
    await add_shelf(hass, clock)
    await call(hass, "light.turn_on", effect=effect, brightness=200)
    assert await async_setup_component(hass, "automation", {"automation": automation})
    (entity_id,) = hass.states.async_entity_ids("automation")

    run = {"entity_id": entity_id, "skip_condition": False}
    await hass.services.async_call("automation", "trigger", run, blocking=True)
    await hass.services.async_call("automation", "turn_off", {"entity_id": entity_id})

    assert attribute(hass, "brightness") == (51 if is_wleds else 200)  # 20 percent, or as it was
    template = in_the_guide("jinja", "'effect'")
    assert Template(template, hass).async_render() is is_wleds


async def test_a_name_that_never_was_one_is_refused(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_shelf(hass, clock)

    for name in ("L-Solid", "L-Runner", "L-Image", "FX_MODE_AURORA"):
        with pytest.raises(ServiceValidationError, match=f"no effect called {name}"):
            await call(hass, "light.turn_on", effect=name)
    assert attribute(hass, "effect") == "Solid"
