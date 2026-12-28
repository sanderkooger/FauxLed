"""What the native effects need of the integration besides their ticks (ADR 0018 and 0025).

That is the controls that only some of them have, how a light comes from a white to a colour, and
what they cost.
"""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from fakes import FakeLight, FakeTime, add_strip, call, control
from harness import get_diagnostics_for_config_entry
from test_native_on_a_strip import attribute, lights_of, sensors_update, start, state, stop, told

INTENSITY = "number.shelf_intensity"
SOFTNESS, DEPTH, WIDTH = (f"number.shelf_{name}" for name in ("softness", "depth", "width"))
ON_TIME = "sensor.shelf_fades_on_time"
WHITE = ("color_temp", "xy")


# --- colours and whites ---------------------------------------------------------------------------


@pytest.mark.parametrize("effect", ["Aurora (native)", "Candle", "Runner"])
async def test_between_a_colour_and_a_white_a_light_jumps(
    hass: HomeAssistant, clock: FakeTime, effect: str
) -> None:
    lights = [FakeLight(f"l{i}", clock, modes=WHITE, latency=0.2) for i in range(2)]
    await start(hass, lights, effect)
    await clock.passes(9.5)

    await call(hass, "light.turn_on", color_temp_kelvin=2700)
    await clock.passes(3)
    # There is nothing between them, so its first command has the white that was asked for.
    assert told(lights[0], 9.5)[0].data["color_temp_kelvin"] == 2700

    await call(hass, "light.turn_on", effect=effect)
    await clock.passes(3)
    first, second = told(lights[0], 12.5)[:2]
    assert ("xy_color" in first.data, first.data["transition"]) == (True, 0)
    assert second.data["transition"] == 1  # and it goes on from there
    await stop(hass, clock)


# --- intensity, softness, depth and width ---------------------------------------------------------


async def test_these_controls_are_numbers(hass: HomeAssistant, clock: FakeTime) -> None:
    await start(hass, lights_of(clock, 2), "Aurora (native)")

    names = ("min", "max", "step", "mode", "unit_of_measurement")
    shown = [hass.states.get(entity_id) for entity_id in (SOFTNESS, DEPTH, WIDTH)]
    assert [(one.state, *(one.attributes.get(name) for name in names)) for one in shown if one] == [
        ("100", 0, 100, 1, "slider", "%"),
        ("80", 0, 100, 1, "slider", "%"),
        ("0", 0, 100, 1, "box", "spots"),
    ]
    for entity_id, value in ((SOFTNESS, 60), (DEPTH, 100), (WIDTH, 3)):
        await control(hass, entity_id, value)
        name = entity_id.removeprefix("number.shelf_")
        assert (float(state(hass, entity_id)), attribute(hass, name)) == (value, value)
    await stop(hass, clock)


async def test_a_control_that_the_effect_ignores_is_not_available(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, *lights_of(clock, 2))

    # That does not depend on whether the strip is on.
    entities = (INTENSITY, SOFTNESS, DEPTH, WIDTH)
    for effect, wanted in (
        ("Solid", []),
        ("Aurora (native)", [*entities]),
        ("Runner", [INTENSITY]),
        ("Candle", [INTENSITY, WIDTH]),
        ("Aurora 2 (native)", [*entities]),
    ):
        await call(hass, "fauxled.set_effect", effect=effect)
        assert [name for name in entities if state(hass, name) != "unavailable"] == wanted
        described = {f"number.shelf_{name}" for name in attribute(hass, "controls")}
        assert described & {*entities} == {*wanted}
    # They keep their values, and so do the attributes of the strip.
    await control(hass, DEPTH, 35)
    await call(hass, "fauxled.set_effect", effect="Runner")
    assert attribute(hass, "depth") == 35


async def test_an_entry_of_a_playlist_can_have_these_controls(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await start(hass, lights_of(clock, 2), "Solid")
    controls = {"intensity": 200, "softness": 50, "depth": 30, "width": 2.5}
    entries = [
        {"effect": "Aurora (native)", "duration": 6, **controls},
        {"effect": "Runner", "duration": 6},
    ]

    await call(hass, "fauxled.start_playlist", entries=entries)
    assert attribute(hass, "playlist") == entries
    assert {name: attribute(hass, name) for name in controls} == controls
    await clock.passes(7)
    assert [attribute(hass, name) for name in controls] == [0, 100, 80, 0]

    for wrong in ({"intensity": 256}, {"softness": 101}, {"depth": -1}, {"width": 101}):
        entry = {"effect": "Aurora (native)", **wrong}
        with pytest.raises(Exception, match="value must be at"):
            await call(hass, "fauxled.start_playlist", entries=[entry])
    await stop(hass, clock)


async def test_depth_shows_on_the_lights(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 4)
    await start(hass, lights, "Aurora (native)", palette="* Color 1")
    await call(hass, "fauxled.set_colors", color1=[255, 0, 0])

    darkest = {}
    for number, depth in enumerate((0, 40, 100)):
        await control(hass, DEPTH, depth)
        await clock.passes(300)
        shown = [call_.data for light in lights for call_ in told(light, 300 * number + 20)]
        # Only the brightness changes, down to what is left of it.
        assert not any("rgb_color" in data for data in shown)
        darkest[depth] = min((data["brightness"] for data in shown), default=255)
    assert darkest[0] == 255
    assert 255 * 0.6 <= darkest[40] < 200
    assert 1 <= darkest[100] < 100
    await stop(hass, clock)


async def test_every_light_can_have_a_flame_of_its_own(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Candle")

    def levels() -> list[int]:
        return [light.last["brightness"] for light in lights]

    # At first the strip is a single flame.
    await clock.passes(10.5)
    assert len({*levels()}) == 1
    await control(hass, WIDTH, 1)
    await clock.passes(10)
    assert len({*levels()}) == 5
    # It has the colour of the strip, and the light goes up and down.
    assert {light.last.get("rgb_color") for light in lights} == {None}
    assert {light.colors[-1] for light in lights} == {(255, 160, 0)}
    await stop(hass, clock)


# --- what they cost -------------------------------------------------------------------------------


async def test_a_sensor_says_how_many_commands_an_effect_needs(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(100.5)
    await sensors_update(hass)

    facts = ("transition", "commands_per_second", "commands_per_second_measured")
    assert [attribute(hass, name, ON_TIME) for name in facts] == [1, 5, 5]
    await control(hass, "number.shelf_seconds_per_spot", 2.5)
    await clock.passes(100)
    await sensors_update(hass)
    assert [attribute(hass, name, ON_TIME) for name in facts] == [2.5, 2, 2]
    sent = sum(len(told(light, 140)) for light in lights)
    assert sent / 60 == pytest.approx(2, abs=0.1)

    # Solid has no ticks, and so none of these numbers.
    await call(hass, "fauxled.set_effect", effect="Solid")
    await clock.passes(100)
    await sensors_update(hass)
    assert [attribute(hass, name, ON_TIME) for name in facts] == [None, None, None]
    assert runtime.commands_per_second is None
    await stop(hass, clock)


async def test_the_diagnostics_have_the_tick_and_the_load(
    hass: HomeAssistant, hass_client: Any, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    lights = lights_of(clock)
    await start(hass, lights)
    await control(hass, INTENSITY, 255)
    await clock.passes(100.5)  # no light is about to answer, which would hold up the report

    (entry,) = hass.config_entries.async_entries("fauxled")
    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert report["native"] == {
        "seconds_per_spot": 1,
        "transition": 0.3,
        "least_seconds_per_spot": 0.5,
        "commands_per_second": 5,
        "commands_per_second_measured": 5,
        "fades_on_time": 1,
    }
    assert {"intensity", "softness", "depth", "width"} < report["strip"].keys()
    await stop(hass, clock)


async def test_a_scene_brings_back_these_controls(hass: HomeAssistant, clock: FakeTime) -> None:
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()
    await start(hass, lights_of(clock, 2), "Aurora (native)")
    await control(hass, DEPTH, 30)
    snapshot = {"scene_id": "calm", "snapshot_entities": ["light.shelf", DEPTH]}
    await hass.services.async_call("scene", "create", snapshot, blocking=True)
    await control(hass, DEPTH, 90)
    await call(hass, "fauxled.set_effect", effect="Solid")

    # Home Assistant sets everything of a scene at once, and leaves out what is unavailable. So the
    # first time, the depth can come too early.
    calm = {"entity_id": "scene.calm"}
    for _ in range(2):
        await hass.services.async_call("scene", "turn_on", calm, blocking=True)

    assert (attribute(hass, "effect"), attribute(hass, "depth")) == ("Aurora (native)", 30)
    await stop(hass, clock)
