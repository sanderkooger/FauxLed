"""The names of effects in Home Assistant, and what becomes of old ones (ADR 0024).

An effect that was renamed still answers to its old name, wherever somebody can name an effect. What
the strip says itself is the name of today.

FauxLed once had more than a hundred other effects. What a strip had saved of them must not keep it
from starting, so it shows Solid instead. An automation or a scene that asks for one is told that
there is no such effect, and nothing else happens.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component
from old_names import RENAMED

from fakes import FakeLight, FakeTime, add_strip, call
from fauxled.catalogue import CATALOGUE
from fauxled.effect import SOLID
from harness import MockConfigEntry, mock_restore_cache_with_extra_data

ROOT = Path(__file__).parents[2]
SERVICES = ROOT / "custom_components/fauxled/services.yaml"
NAMES = ["Solid", "Aurora (native)", "Aurora 2 (native)", "Candle"]
NAMES += ["Runner Dark", "Runner Random", "Runner Wave"]
# What somebody may have written for an effect that was renamed: its old name, or its old code.
OLD = [
    pytest.param(text, name, id=text)
    for was, old, _, name in RENAMED
    for text in (old, old.lower(), was)
]
# As people saw them last, as they were called before that, what was saved, and what never was one.
GONE = ("L-Rainbow", "Rainbow", "l-aurora", "Duet", "FX_MODE_RAINBOW_CYCLE", "Nothing at all")

# What version 0.6.0 said and saved while it played its own playlist.
STATE_OF_0_6_0 = {
    "effect": "L-Rainbow",
    "brightness": 77,
    "color_mode": "brightness",
    "supported_color_modes": ["rgb"],
    "playlist": [
        {"effect": "L-Aurora", "duration": 4.0, "palette": "Ocean", "speed": 200},
        {"effect": "Runner", "duration": 6.0, "direction": "backward"},
        {"effect": "L-Rainbow", "duration": 30.0, "intensity": 7, "check1": True},
        {"effect": "Tide", "duration": 20.0, "softness": 50},
    ],
    "playlist_entry": 3,
    "unsuitable_effects": ["Tide"],
    "supported_features": 36,
}
SAVED_BY_0_6_0 = {
    "on": True,
    "brightness": 77,
    "strip": {
        "effect": "FX_MODE_RAINBOW_CYCLE",
        **{"speed": 128, "intensity": 7, "custom1": 128, "custom2": 128, "custom3": 16},
        **{"check1": True, "check2": False, "check3": False, "palette": 0},
        **{"color1": [0, 80, 255], "color2": [9, 9, 9], "color3": [0, 0, 0]},
        **{"seconds_per_spot": 2.5, "direction": "center_out"},
        **{"softness": 100.0, "depth": 80.0, "width": 0.0},
        **{"master_speed": 1.5, "seed": 2772917219, "effect_ms": 1000.0, "strip_ms": 6000.0},
        **{"before": [[255, 0, 0]], "changed_ms": 5000.0, "memory": None, "native": None},
        "playlist": {
            "entries": [
                {"effect": "FX_MODE_AURORA", "ms": 4000, "palette": 9, "speed": 200},
                {"effect": "FAUXLED_RUNNER", "ms": 6000, "direction": "backward"},
                {"effect": "FX_MODE_RAINBOW_CYCLE", "ms": 30000, "intensity": 7, "check1": True},
                {"effect": "FAUXLED_TIDE", "ms": 20000, "softness": 50},
            ],
            **{"repeat": 2, "crossfade_ms": 500.0, "entry": 2, "entry_ms": 1000.0},
        },
    },
}


def attribute(hass: HomeAssistant, name: str) -> Any:
    return hass.states.get("light.shelf").attributes.get(name)


async def restored(hass: HomeAssistant, clock: FakeTime, saved: dict[str, Any]) -> FakeLight:
    """Start Home Assistant with a strip that had saved this, and return its only light."""
    before = State("light.shelf", "on" if saved["on"] else "off", STATE_OF_0_6_0)
    mock_restore_cache_with_extra_data(hass, [(before, saved)])
    light = FakeLight("a", clock, latency=0)
    await add_strip(hass, light)
    return light


# --- what people see ------------------------------------------------------------------------------


async def test_the_list_has_solid_and_the_native_effects(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    assert attribute(hass, "effect_list") == NAMES


def test_the_examples_of_the_services_are_names_that_people_see() -> None:
    services = yaml.safe_load(SERVICES.read_text(encoding="utf-8"))
    entries = json.loads(services["start_playlist"]["fields"]["entries"]["example"])
    examples = [
        services["set_effect"]["fields"]["effect"]["example"],
        *json.loads(services["self_test"]["fields"]["effects"]["example"]),
        *(entry["effect"] for entry in entries),
    ]

    assert len(examples) >= 4
    assert {*examples} <= {spec.name for spec in CATALOGUE.values()}


@pytest.mark.parametrize("service", ["light.turn_on", "fauxled.set_effect"])
async def test_capitals_make_no_difference(
    hass: HomeAssistant, clock: FakeTime, service: str
) -> None:
    entry = await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")

    for code, spec in CATALOGUE.items():
        for name in (spec.name, spec.name.lower(), spec.name.upper()):
            await call(
                hass, "fauxled.set_effect", effect="Candle" if spec.code == SOLID else "Solid"
            )
            await call(hass, service, effect=name)

            look = entry.runtime_data.look
            assert (look["effect"], attribute(hass, "effect")) == (code, spec.name)


async def test_a_light_group_has_the_same_effects_and_hands_on_old_names(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")
    options = {"group_type": "light", "name": "Corner", "entities": ["light.shelf"]}
    group = MockConfigEntry(
        domain="group", title="Corner", options={**options, "hide_members": False, "all": False}
    )
    group.add_to_hass(hass)
    assert await hass.config_entries.async_setup(group.entry_id)
    await hass.async_block_till_done()

    for asked_for, effect in (("runner wave", "Runner Wave"), ("Dark Runner", "Runner Dark")):
        data = {"entity_id": "light.corner", "effect": asked_for}
        await hass.services.async_call("light", "turn_on", data, blocking=True)
        await hass.async_block_till_done()

        corner = hass.states.get("light.corner").attributes
        assert (attribute(hass, "effect"), corner["effect"]) == (effect, effect)
    assert corner["effect_list"] == sorted(NAMES)


# --- whoever asks for an effect by its old name ---------------------------------------------------


@pytest.mark.parametrize("service", ["light.turn_on", "fauxled.set_effect"])
@pytest.mark.parametrize(("old", "name"), OLD)
async def test_an_effect_can_be_chosen_by_its_old_name(
    hass: HomeAssistant, clock: FakeTime, service: str, old: str, name: str
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")

    await call(hass, service, effect=old)

    assert attribute(hass, "effect") == name


@pytest.mark.parametrize(("old", "name"), OLD)
async def test_a_playlist_and_the_self_test_take_old_names_too(
    hass: HomeAssistant, clock: FakeTime, old: str, name: str
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")

    entries = [{"effect": old, "duration": 5}, {"effect": "Solid", "duration": 5}]
    await call(hass, "fauxled.start_playlist", entries=entries)
    assert [entry["effect"] for entry in attribute(hass, "playlist")] == [name, "Solid"]
    assert attribute(hass, "effect") == name

    data = {"entity_id": "light.shelf", "effects": [old, name], "duration": 1}
    testing = hass.async_create_task(
        hass.services.async_call("fauxled", "self_test", data, blocking=True, return_response=True)
    )
    await clock.passes(4)
    assert testing.result()["light.shelf"]["effects"] == {name: True}  # that is one effect


@pytest.mark.parametrize(("old", "name"), OLD)
async def test_a_scene_from_before_the_update_brings_the_effect_back(
    hass: HomeAssistant, clock: FakeTime, old: str, name: str
) -> None:
    look = {"state": "on", "effect": old, "brightness": 77}
    scene = {"name": "Evening", "entities": {"light.shelf": look}}
    entry = await add_strip(hass, FakeLight("a", clock))
    assert await async_setup_component(hass, "scene", {"scene": [scene]})
    await hass.async_block_till_done()
    evening = {"entity_id": "scene.evening"}

    await hass.services.async_call("scene", "turn_on", evening, blocking=True)
    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == (name, 77)
    await clock.passes(5)
    phase = entry.runtime_data.saved["strip"]["native"]["phase"]

    # Home Assistant compares the names, finds that they differ, and switches the strip on again.
    # The effect goes on all the same, and does not begin anew.
    await hass.services.async_call("scene", "turn_on", evening, blocking=True)
    await clock.passes(1)
    assert entry.runtime_data.saved["strip"]["native"]["phase"] == pytest.approx(phase + 1, abs=0.1)


async def test_whoever_compares_the_effect_has_to_know_its_name_of_today(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on", effect="Runner")

    def says(template: str) -> bool:
        answer: bool = Template(f"{{{{ {template} }}}}", hass).async_render()
        return answer

    # This is what an old name cannot do, because a strip does not know who reads its effect.
    assert not says("is_state_attr('light.shelf', 'effect', 'Runner')")
    assert says("is_state_attr('light.shelf', 'effect', 'Runner Wave')")
    # So the guide has a template that is right before the update and after it.
    guide = (ROOT / "docs/guide.md").read_text(encoding="utf-8")
    (template,) = re.findall(r"```jinja\n\{\{ (.*?) \}\}\n```", guide)
    assert says(template)
    await call(hass, "light.turn_on", effect="Runner Dark")
    assert not says(template)


# --- whoever asks for an effect that is gone ------------------------------------------------------


@pytest.mark.parametrize("name", GONE)
async def test_an_effect_that_is_gone_is_refused(
    hass: HomeAssistant, clock: FakeTime, name: str
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(1)

    for service, data in (
        ("light.turn_on", {"effect": name, "brightness": 7}),
        ("fauxled.set_effect", {"effect": name}),
        ("fauxled.start_playlist", {"entries": [{"effect": "Solid"}, {"effect": name}]}),
        ("fauxled.self_test", {"effects": ["Solid", name]}),
    ):
        with pytest.raises(ServiceValidationError, match=f"no effect called {name}"):
            await call(hass, service, **data)

    # Nothing else of what was asked for has happened either.
    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == ("Runner Wave", 255)
    assert attribute(hass, "playlist") is None


async def test_a_scene_with_an_effect_that_is_gone_changes_nothing(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "scene", {})
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on", effect="Runner Wave")
    look = {"state": "on", "effect": "L-Rainbow", "brightness": 77}

    with pytest.raises(ServiceValidationError, match="no effect called L-Rainbow"):
        await hass.services.async_call(
            "scene", "apply", {"entities": {"light.shelf": look}}, blocking=True
        )

    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == ("Runner Wave", 255)


# --- the first start after the update -------------------------------------------------------------


async def test_what_0_6_0_saved_goes_on_with_solid(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    light = await restored(hass, clock, SAVED_BY_0_6_0)

    # All that still means something is as it was.
    look = [attribute(hass, name) for name in ("effect", "brightness", "rgb_color")]
    assert look == ["Solid", 77, (0, 80, 255)]
    motion = [attribute(hass, name) for name in ("seconds_per_spot", "direction", "master_speed")]
    assert motion == [2.5, "center_out", 1.5]
    # The playlist goes on in the same entry, and each one takes as long as before.
    assert attribute(hass, "playlist") == [
        {"effect": "Solid", "duration": 4, "palette": "Ocean"},
        {"effect": "Runner Wave", "duration": 6, "direction": "backward"},
        {"effect": "Solid", "duration": 30},
        {"effect": "Solid", "duration": 20, "softness": 50},
    ]
    assert attribute(hass, "playlist_entry") == 3
    await clock.passes(1)
    assert light.last["rgb_color"] == (0, 80, 255)
    (warning,) = [line for line in caplog.messages if "Solid" in line]
    assert warning == (
        "The strip Shelf shows Solid where it had an effect that FauxLed has no more: "
        "FAUXLED_TIDE, FX_MODE_AURORA, FX_MODE_RAINBOW_CYCLE"
    )
    await clock.passes(28.5)
    assert attribute(hass, "playlist_entry") == 4
    await clock.passes(20 + 4)
    assert (attribute(hass, "playlist_entry"), attribute(hass, "effect")) == (2, "Runner Wave")


@pytest.mark.parametrize("effect", ["FX_MODE_AURORA", "FAUXLED_DUET", "L-Rainbow", "l-solid"])
async def test_a_strip_that_was_off_stays_off(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture, effect: str
) -> None:
    strip = SAVED_BY_0_6_0["strip"] | {"effect": effect, "playlist": None}
    light = await restored(hass, clock, {"on": False, "brightness": 40, "strip": strip})
    await clock.passes(3)
    assert (hass.states.get("light.shelf").state, light.calls) == ("off", [])
    (warning,) = [line for line in caplog.messages if "no more" in line]
    assert warning.endswith(f": {effect}")

    await call(hass, "light.turn_on")
    await clock.passes(1)

    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == ("Solid", 40)
    assert light.last["rgb_color"] == (0, 80, 255)


async def test_a_strip_with_an_effect_that_is_left_goes_on_with_it(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    native = {"phase": 2.5, "shortest": 1.0}
    strip = SAVED_BY_0_6_0["strip"] | {"effect": "FAUXLED_RUNNER", "playlist": None}
    await restored(hass, clock, {"on": True, "brightness": 77, "strip": strip | {"native": native}})

    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == ("Runner Wave", 77)
    assert not [line for line in caplog.messages if "Solid" in line]


async def test_what_0_8_0_saved_goes_on_under_the_names_of_today(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    entries = [
        {"effect": "FAUXLED_DARK_RUNNER", "ms": 4000, "palette": 73},
        {"effect": "FAUXLED_RUNNER", "ms": 6000, "direction": "backward"},
    ]
    playlist = {"entries": entries, "repeat": 0, "crossfade_ms": 750.0}
    strip = {
        **{"effect": "FAUXLED_DARK_RUNNER", "palette": 73, "seed": 5, "master_speed": 1.0},
        **{"color1": [255, 160, 0], "color2": [0, 0, 0], "color3": [0, 0, 0]},
        **{"seconds_per_spot": 1.0, "direction": "forward", "intensity": 0, "softness": 100},
        **{"depth": 80, "width": 0, "native": {"phase": 1.0}},
        "playlist": {**playlist, "entry": 0, "entry_ms": 1000.0},
    }

    await restored(hass, clock, {"on": True, "brightness": 77, "strip": strip})

    assert [attribute(hass, name) for name in ("effect", "palette")] == ["Runner Dark", "Christmas"]
    renamed = [(entry["effect"], entry["duration"]) for entry in attribute(hass, "playlist")]
    assert renamed == [("Runner Dark", 4), ("Runner Wave", 6)]
    assert not [line for line in caplog.messages if "Solid" in line]
    await clock.passes(3.5)
    assert (attribute(hass, "effect"), attribute(hass, "direction")) == ("Runner Wave", "backward")
