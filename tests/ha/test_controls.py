"""The sliders and the lists on the page of a strip (H2)."""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.json import json_bytes
from homeassistant.setup import async_setup_component

from fakes import FakeLight, FakeTime, add_strip, call, control
from fauxled.manifest import load_palettes
from harness import async_capture_events, mock_restore_cache_with_extra_data

MASTER_SPEED, FRAME_RATE = "number.shelf_master_speed", "number.shelf_frame_rate"
PALETTE, DELIVERY_MODE = "select.shelf_palette", "select.shelf_delivery_mode"
SECONDS_PER_SPOT, DIRECTION = "number.shelf_seconds_per_spot", "select.shelf_direction"
CONTROLS = (MASTER_SPEED, PALETTE, SECONDS_PER_SPOT, DIRECTION)
SETTINGS = {FRAME_RATE, DELIVERY_MODE}  # which are not a part of the look
# Only native effects have these, and test_native_catalogue_on_a_strip.py is about that.
SOMETIMES = {f"number.shelf_{name}" for name in ("intensity", "softness", "depth", "width")}


def values(hass: HomeAssistant) -> list[str]:
    return [hass.states.get(entity_id).state for entity_id in CONTROLS]


def attribute(hass: HomeAssistant, name: str) -> Any:
    return hass.states.get("light.shelf").attributes.get(name)


async def test_the_controls_belong_to_the_strip(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, "shelf")
    controls = {e.entity_id: e for e in entities if e.domain in ("number", "select")}
    strip = registry.async_get("light.shelf")
    assert strip is not None
    assert set(controls) == {*CONTROLS, *SETTINGS, *SOMETIMES}
    assert {entity.device_id for entity in controls.values()} == {strip.device_id}
    assert {name for name, e in controls.items() if e.entity_category} == SETTINGS
    assert {controls[name].entity_category for name in SETTINGS} == {"config"}
    assert values(hass) == ["1.0", "Default", "1.0", "forward"]
    assert hass.states.get(FRAME_RATE).state == "10"
    assert {hass.states.get(name).state for name in SOMETIMES} == {"unavailable"}


async def test_the_sliders_of_wleds_effects_are_removed(hass: HomeAssistant) -> None:
    entry = await add_strip(hass, FakeLight("a"))
    registry = er.async_get(hass)
    usual = {e.entity_id for e in er.async_entries_for_config_entry(registry, "shelf")}
    for name in ("speed", "intensity"):  # as version 0.6.0 left them
        registry.async_get_or_create(
            "number",
            "fauxled",
            f"shelf_{name}",
            config_entry=entry,
            suggested_object_id=f"shelf_effect_{name}",
        )
    assert "number.shelf_effect_speed" in registry.entities

    assert await hass.config_entries.async_reload("shelf")
    await hass.async_block_till_done()

    # They would be "unavailable" for ever, and the user would have to look for them. The intensity
    # of native effects is a number of its own, and inherits nothing from the old one.
    assert {e.entity_id for e in er.async_entries_for_config_entry(registry, "shelf")} == usual
    assert "number.shelf_intensity" in usual


@pytest.mark.parametrize(
    ("entity_id", "limits"),
    [
        (MASTER_SPEED, (0.1, 5, 0.1)),
        (SECONDS_PER_SPOT, (0.1, 60, 0.1)),
        (FRAME_RATE, (1, 60, 1)),
    ],
)
async def test_a_slider_has_the_scale_of_its_control(
    hass: HomeAssistant, entity_id: str, limits: tuple[float, float, float]
) -> None:
    await add_strip(hass, FakeLight("a"))

    attributes = hass.states.get(entity_id).attributes
    assert tuple(attributes[name] for name in ("min", "max", "step")) == limits
    for value in (limits[0] - 0.1, limits[1] + 0.1):
        with pytest.raises(ServiceValidationError):
            await control(hass, entity_id, value)


async def test_the_palette_list_has_all_palettes(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    options = hass.states.get(PALETTE).attributes["options"]
    assert options == [palette.name for palette in load_palettes()]


async def test_the_palette_list_says_what_each_palette_looks_like(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    attributes = hass.states.get(PALETTE).attributes
    gradients = attributes["gradients"]
    assert [*gradients] == attributes["options"]
    # A stop is its position and its colour, on WLED's scale, as in the manifest.
    stored = {palette.name: palette.stops or () for palette in load_palettes()}
    assert gradients["Sunset"] == [[stop.position, *stop.rgb] for stop in stored["Sunset"]]
    # One without positions is spread evenly.
    assert gradients["Party"][:2] == [[0, *stored["Party"][0].rgb], [17, *stored["Party"][1].rgb]]
    assert len(gradients["Party"]) == 16
    # A colour of the strip is its number, so that whoever draws the palette can follow it.
    assert gradients["* Color 1"] == [[0, 1]]
    assert gradients["* Colors 1&2"] == [[0, 1], [85, 1], [170, 2], [255, 2]]
    assert gradients["* Color Gradient"] == [[0, 3], [128, 2], [255, 1]]
    # Christmas is not WLED's but FauxLed's own, and somebody chooses it like any other.
    assert attributes["options"][-1] == "Christmas"
    assert gradients["Christmas"] == [
        [0, 255, 0, 0],
        [51, 0, 128, 0],
        [102, 255, 0, 0],
        [153, 0, 128, 0],
        [204, 255, 0, 0],
        [255, 0, 128, 0],
    ]
    # These two have no colours of their own.
    assert {name for name, stops in gradients.items() if stops is None} == {
        "Default",
        "* Random Cycle",
    }


async def test_the_gradients_follow_the_third_colour(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))

    def bands() -> list[int]:
        gradients = hass.states.get(PALETTE).attributes["gradients"]
        return [number for _, number in gradients["* Colors Only"]]

    assert bands() == [1, 1, 2, 2]  # the third colour is black at first, and then it is left out

    await call(hass, "fauxled.set_colors", color3=[0, 0, 255])

    assert bands() == [1, 1, 2, 2, 3, 3]


async def test_the_gradients_are_small_and_stay_out_of_the_history(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    state = hass.states.get(PALETTE)
    assert len(json_bytes(state.attributes["gradients"])) < 12_000
    # The recorder leaves these out, and stores no attributes at all of more than 16 kB.
    assert {"gradients", "options"} <= state.state_info["unrecorded_attributes"]


async def test_a_control_changes_the_strip(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(1)

    await control(hass, MASTER_SPEED, 2.5)
    await control(hass, PALETTE, "Lava")
    await control(hass, SECONDS_PER_SPOT, 0.7)
    await control(hass, DIRECTION, "backward")

    names = ("effect", "master_speed", "palette", "seconds_per_spot", "direction")
    look = [attribute(hass, name) for name in names]
    assert look == ["Runner Wave", 2.5, "Lava", 0.7, "backward"]
    assert values(hass) == ["2.5", "Lava", "0.7", "backward"]


async def test_the_controls_follow_what_the_services_set(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))

    await call(hass, "fauxled.set_speed", master_speed=0.5)
    await call(hass, "fauxled.set_palette", palette="Ocean")

    assert values(hass) == ["0.5", "Ocean", "1.0", "forward"]


async def test_the_controls_can_be_set_while_the_strip_is_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    await control(hass, MASTER_SPEED, 2)
    await clock.passes(1)

    assert light.calls == []
    assert (hass.states.get("light.shelf").state, values(hass)[0]) == ("off", "2.0")


async def test_the_controls_come_back_after_a_restart_without_a_detour(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    strip = {"effect": "FAUXLED_RUNNER_WAVE", "master_speed": 0.3}
    motion = {"seconds_per_spot": 1.5, "direction": "edges_in", "width": 7}
    saved = {"on": True, "brightness": 9, "strip": {**strip, **motion, "palette": 11}}
    mock_restore_cache_with_extra_data(hass, [(State("light.shelf", "on"), saved)])
    changes = async_capture_events(hass, "state_changed")

    await add_strip(hass, FakeLight("a", clock))

    assert values(hass) == ["0.3", "Rainbow", "1.5", "edges_in"]
    assert attribute(hass, "width") == 7
    seen = {
        name: {e.data["new_state"].state for e in changes if e.data["entity_id"] == name}
        for name in CONTROLS
    }
    # The value of a new strip would be a lie in the history, and could start an automation.
    assert [seen[name] for name in CONTROLS] == [{value} for value in values(hass)]


async def test_a_scene_brings_back_the_controls_that_are_in_it(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=77)
    await call(hass, "fauxled.set_speed", master_speed=0.7)
    await call(hass, "fauxled.set_palette", palette="Lava")
    await control(hass, SECONDS_PER_SPOT, 20)
    await control(hass, DIRECTION, "center_out")
    calm = {"scene_id": "calm", "snapshot_entities": ["light.shelf", *CONTROLS]}
    await hass.services.async_call("scene", "create", calm, blocking=True)
    before = [attribute(hass, "effect"), *values(hass)]
    await call(hass, "light.turn_on", effect="Aurora (native)", brightness=200)
    await call(hass, "fauxled.set_speed", master_speed=3)
    await call(hass, "fauxled.set_palette", palette="Default")
    await control(hass, SECONDS_PER_SPOT, 1)
    await control(hass, DIRECTION, "forward")
    after = [attribute(hass, "effect"), *values(hass)]
    assert not any(was == now for was, now in zip(before, after, strict=True))

    scene = {"entity_id": "scene.calm"}
    await hass.services.async_call("scene", "turn_on", scene, blocking=True)

    assert [attribute(hass, "effect"), *values(hass)] == before
    assert attribute(hass, "brightness") == 77
