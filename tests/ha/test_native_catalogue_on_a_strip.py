"""What the later native effects need of the integration (ADR 0018).

That is white light, strips that an effect does not suit, three more controls, and what a palette
and a network make of all that.
"""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component

from fakes import FakeLight, FakeTime, add_lights, add_strip, call, control
from fauxled.engine import Strip
from fauxled.native import Motion
from fauxled.playlist import Entry, Playlist
from harness import (
    MockConfigEntry,
    get_diagnostics_for_config_entry,
    mock_restore_cache_with_extra_data,
)
from test_native_on_a_strip import attribute, lights_of, sensors_update, start, state, stop, told

SOFTNESS, DEPTH, WIDTH = (f"number.shelf_{name}" for name in ("softness", "depth", "width"))
ON_TIME = "sensor.shelf_fades_on_time"
WHITE = ("color_temp", "xy")


def chosen(entry: MockConfigEntry) -> str:
    """Return the code of the effect. The light only has its name while it is on."""
    code: str = entry.runtime_data.look["effect"]
    return code


def whites(light: FakeLight, begin: float = 0) -> list[int]:
    """Return the temperatures that a light was told since a moment."""
    return [call_.data["color_temp_kelvin"] for call_ in told(light, begin)]


# --- Tide, which is made of whites ----------------------------------------------------------------


async def test_a_tide_is_told_in_whites_that_all_lights_have(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight(f"l{i}", clock, modes=WHITE, latency=0.3) for i in range(3)]
    lights[0]._attr_min_color_temp_kelvin = 2700
    lights[1]._attr_max_color_temp_kelvin = 5000
    lights[2] = FakeLight("l2", clock, modes=("rgbww",), latency=0.3)
    await start(hass, lights, "Tide")
    await call(hass, "fauxled.set_palette", palette="* Color 1")  # which has no meaning here
    await control(hass, DEPTH, 100)
    await clock.passes(60)

    for light in lights[:2]:
        # A command has a temperature, and nothing of a colour. The brightness never changes.
        assert all(
            call_.data.keys() <= {"color_temp_kelvin", "brightness", "transition"}
            for call_ in told(light)
        )
        assert {*whites(light, 20)} == {2700, 5000}
        assert light.last["transition"] == 8.2
        assert light.color_mode == "color_temp"
    # A light with two kinds of white LEDs gets the share of each of them, and none of the others.
    shares = [call_.data["rgbww_color"] for call_ in told(lights[2], 20)]
    assert {share[:3] for share in shares} == {(0, 0, 0)}
    assert len({*shares}) == 2
    # Its colour has no influence on what one sees, so only the brightness can be adjusted.
    assert attribute(hass, "color_mode") == "brightness"
    await stop(hass, clock)


async def test_a_tide_is_refused_if_a_light_has_no_adjustable_white(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [
        FakeLight("a", clock, modes=WHITE),
        FakeLight("b", clock, modes=("rgb",)),
        FakeLight("c", clock, modes=("brightness",)),
    ]
    entry = await add_strip(hass, *lights)

    message = r"Tide needs an adjustable white, .* light\.b, light\.c$"
    with pytest.raises(ServiceValidationError, match=message):
        await call(hass, "light.turn_on", effect="Tide")
    await clock.passes(5)

    # Nobody gets a colour that only looks like white: nothing has happened at all.
    assert (state(hass, "light.shelf"), chosen(entry)) == ("off", "FX_MODE_STATIC")
    assert [light.calls for light in lights] == [[]] * 3


async def test_a_light_without_an_adjustable_white_that_comes_later_is_left_out(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    lights = [FakeLight("a", clock, modes=WHITE), FakeLight("b", clock, modes=("rgb",))]
    # As long as the integration of the second one has not started, nobody knows what it can do.
    await add_lights(hass, lights[0])
    await start(hass, lights, "Tide")
    await clock.passes(10)
    assert len(whites(lights[0])) > 1

    await hass.data["light"].async_add_entities([lights[1]])
    await clock.passes(30)

    assert lights[1].calls == []
    assert len(whites(lights[0], 11)) > 2
    (warning,) = [line for line in caplog.messages if "adjustable white" in line]
    assert warning == "light.b has no adjustable white, so the strip Shelf leaves it out of Tide"
    # Any other effect has it again.
    await call(hass, "light.turn_on", effect="Duet")
    await clock.passes(5)
    assert "rgb_color" in lights[1].calls[0].data
    await stop(hass, clock)


@pytest.mark.parametrize("effect", ["Duet", "Runner"])
async def test_between_a_colour_and_a_white_a_light_jumps(
    hass: HomeAssistant, clock: FakeTime, effect: str
) -> None:
    lights = [FakeLight(f"l{i}", clock, modes=WHITE, latency=0.2) for i in range(2)]
    await start(hass, lights, effect)
    await clock.passes(9.5)

    await call(hass, "light.turn_on", effect="Tide")
    await clock.passes(3)
    first, second = told(lights[0], 9.5)[:2]
    assert ("color_temp_kelvin" in first.data, first.data["transition"]) == (True, 0)
    assert second.data["transition"] > 1  # and it goes on from there

    await call(hass, "light.turn_on", effect=effect)
    await clock.passes(3)
    first = told(lights[0], 12.5)[0]
    assert ("xy_color" in first.data, first.data["transition"]) == (True, 0)
    await stop(hass, clock)


# --- strips that an effect does not suit ----------------------------------------------------------


@pytest.mark.parametrize(
    ("count", "message"),
    [
        (1, "Duet needs at least 2 lights, and this strip has 1"),
        (9, "Duet is for at most 8 lights, and this strip has 9"),
    ],
)
async def test_a_duet_is_for_two_to_eight_lights(
    hass: HomeAssistant, clock: FakeTime, count: int, message: str
) -> None:
    entry = await add_strip(hass, *lights_of(clock, count))
    entries = [{"effect": "L-Rainbow"}, {"effect": "Duet"}]

    for service, data in (
        ("light.turn_on", {"effect": "Duet"}),
        ("fauxled.set_effect", {"effect": "duet"}),
        ("fauxled.start_playlist", {"entries": entries}),
        ("fauxled.self_test", {"effects": ["Duet"]}),
    ):
        with pytest.raises(ServiceValidationError, match=message):
            await call(hass, service, **data)
    assert (state(hass, "light.shelf"), chosen(entry)) == ("off", "FX_MODE_STATIC")
    assert attribute(hass, "playlist") is None


async def test_the_next_effect_is_one_that_suits_the_strip(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    # There are too many lights for Duet, and none of them has an adjustable white for Tide.
    entry = await add_strip(hass, *lights_of(clock, 9))

    for before, after in (("CURTAIN", "EMBERS"), ("SWELL", "TRAIL")):
        await call(hass, "fauxled.set_effect", effect=before)
        await call(hass, "fauxled.next_effect")
        assert chosen(entry) == f"FAUXLED_{after}"
        await call(hass, "fauxled.previous_effect")
        assert chosen(entry) == f"FAUXLED_{before}"
    # The list has the same effects everywhere. Another one says which of them have no use here.
    assert {"Duet", "Tide"} < {*attribute(hass, "effect_list")}
    assert attribute(hass, "unsuitable_effects") == ["Duet", "Tide"]


async def test_the_strip_says_why_an_effect_does_not_suit_it(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, *lights_of(clock, 9))

    reasons = attribute(hass, "unsuitable_reasons")

    assert [*reasons] == attribute(hass, "unsuitable_effects")
    assert reasons["Duet"] == "Duet is for at most 8 lights, and this strip has 9"
    assert reasons["Tide"].startswith("Tide needs an adjustable white, which these lights do not")
    # It is what somebody is told who chooses the effect all the same.
    for effect, reason in reasons.items():
        with pytest.raises(ServiceValidationError) as refused:
            await call(hass, "light.turn_on", effect=effect)
        assert str(refused.value) == reason
    unrecorded = hass.states.get("light.shelf").state_info["unrecorded_attributes"]
    assert {"unsuitable_effects", "unsuitable_reasons"} <= unrecorded


def restored(hass: HomeAssistant, count: int, change: Any) -> None:
    """Let a strip have been on, with so many lights, before Home Assistant was restarted."""
    strip = Strip([f"light.l{i}" for i in range(count)])
    strip.master_speed = 2
    strip.motion = Motion(3)
    change(strip)
    saved = {"on": True, "brightness": 90, "strip": strip.snapshot()}
    mock_restore_cache_with_extra_data(hass, [(State("light.shelf", "on"), saved)])


@pytest.mark.parametrize(
    ("change", "count", "why"),
    [
        (lambda s: s.select("FAUXLED_DUET"), 9, "Duet is for 8 lamps at most"),
        (lambda s: s.select("FAUXLED_TIDE"), 5, "Tide needs lamps with an adjustable white"),
        (
            lambda s: s.play(
                Playlist(
                    (Entry("FX_MODE_BLINK", 5000, {"seconds_per_spot": 3}), Entry("FAUXLED_DUET"))
                )
            ),
            9,
            "Duet is for 8 lamps at most",
        ),
    ],
)
async def test_a_strip_that_was_changed_goes_on_with_plain_light(
    hass: HomeAssistant,
    clock: FakeTime,
    caplog: pytest.LogCaptureFixture,
    change: Any,
    count: int,
    why: str,
) -> None:
    # Somebody has added lights to the strip, or has exchanged some of them.
    restored(hass, 5, change)

    await add_strip(hass, *lights_of(clock, count, latency=0))
    await clock.passes(3)

    print(state(hass, "light.shelf"), hass.states.get("light.shelf"), caplog.messages)
    assert (state(hass, "light.shelf"), attribute(hass, "effect")) == ("on", "Solid")
    assert (attribute(hass, "brightness"), attribute(hass, "playlist")) == (90, None)
    assert (attribute(hass, "master_speed"), attribute(hass, "seconds_per_spot")) == (2, 3)
    (warning,) = [line for line in caplog.messages if "Solid" in line]
    assert warning == f"The strip Shelf goes on with Solid: {why}"
    await stop(hass, clock)


async def test_the_self_test_plays_what_suits_the_strip(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    # Without a choice, it leaves out the others: a test in test_services.py is about that.
    await add_strip(hass, *(FakeLight(f"l{i}", clock, modes=WHITE, latency=0.05) for i in range(2)))
    data = {"entity_id": "light.shelf", "effects": ["Tide", "Duet"], "duration": 5}

    testing = hass.async_create_task(
        hass.services.async_call("fauxled", "self_test", data, blocking=True, return_response=True)
    )
    await clock.passes(20)

    report = (await testing)["light.shelf"]
    assert (report["effects"], report["passed"]) == ({"Tide": True, "Duet": True}, True)
    assert attribute(hass, "unsuitable_effects") == []


# --- softness, depth and width --------------------------------------------------------------------


async def test_the_new_controls_are_numbers(hass: HomeAssistant, clock: FakeTime) -> None:
    await start(hass, lights_of(clock, 2), "Swell")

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
    for effect, wanted in (
        ("Solid", []),
        ("L-Rainbow", []),
        ("Runner", []),
        ("Duet", [SOFTNESS]),
        ("Embers", [DEPTH]),
        ("Trail", [WIDTH]),
        ("Swell", [SOFTNESS, DEPTH, WIDTH]),
    ):
        await call(hass, "fauxled.set_effect", effect=effect)
        entities = (SOFTNESS, DEPTH, WIDTH)
        assert [name for name in entities if state(hass, name) != "unavailable"] == wanted
        described = {f"number.shelf_{name}" for name in attribute(hass, "controls")}
        assert described & {*entities} == {*wanted}
    # They keep their values, and so do the attributes of the strip.
    await control(hass, DEPTH, 35)
    await call(hass, "fauxled.set_effect", effect="L-Rainbow")
    assert attribute(hass, "depth") == 35


async def test_an_entry_of_a_playlist_can_have_the_new_controls(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await start(hass, lights_of(clock, 2), "Solid")
    entries = [
        {"effect": "Swell", "duration": 6, "softness": 50, "depth": 30, "width": 2.5},
        {"effect": "L-Rainbow", "duration": 6},
    ]

    await call(hass, "fauxled.start_playlist", entries=entries)
    assert attribute(hass, "playlist") == entries
    names = ("softness", "depth", "width")
    assert [attribute(hass, name) for name in names] == [50, 30, 2.5]
    await clock.passes(7)
    assert [attribute(hass, name) for name in names] == [100, 80, 0]

    for wrong in ({"softness": 101}, {"depth": -1}, {"width": 101}):
        with pytest.raises(Exception, match="value must be at"):
            await call(hass, "fauxled.start_playlist", entries=[{"effect": "Swell", **wrong}])
    await stop(hass, clock)


async def test_depth_shows_on_the_lights(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 4)
    await start(hass, lights, "Swell")
    await control(hass, DEPTH, 60)
    await clock.passes(60)

    for light in lights:
        # Only the brightness changes, down to what is left of it.
        assert {call_.data["brightness"] for call_ in told(light, 20)} == {102, 255}
        assert not any("rgb_color" in call_.data for call_ in told(light, 20))
    await stop(hass, clock)


# --- what a palette and a network make of it ------------------------------------------------------


async def test_a_sensor_says_what_became_of_the_palette_and_of_the_load(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights, "Runner")
    await clock.passes(100)
    await sensors_update(hass)

    facts = ("palette_knots", "commands_per_second", "commands_per_second_measured")
    assert [attribute(hass, name, ON_TIME) for name in facts] == [6, 1.5, 1.5]
    # At a faster pace, there is no time for all colours of the palette.
    await control(hass, "number.shelf_seconds_per_spot", 1)
    await clock.passes(100)
    await sensors_update(hass)
    assert [attribute(hass, name, ON_TIME) for name in facts] == [3, 3, 3]
    sent = sum(len(told(light, 140)) for light in lights)
    assert sent / 60 == pytest.approx(3, abs=0.1)

    # One that takes its colours straight from the palette has no knots of it, and one that stands
    # still sends nothing.
    await call(hass, "fauxled.set_effect", effect="Spread")
    await clock.passes(100)
    await sensors_update(hass)
    assert [attribute(hass, name, ON_TIME) for name in facts] == [None, 0, 0]
    assert runtime.commands_per_second == 0
    await stop(hass, clock)
    assert runtime.commands_per_second is None


async def test_the_diagnostics_have_the_knots_and_the_load(
    hass: HomeAssistant, hass_client: Any, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    lights = lights_of(clock)
    await start(hass, lights, "Curtain")
    await clock.passes(101)

    (entry,) = hass.config_entries.async_entries("fauxled")
    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert report["native"] == {
        "seconds_per_spot": 4,
        "spots_per_fade": 1,
        "spots_per_wave": 5,
        "fades_per_wave": 1,
        "palette_knots": 6,
        "commands_per_second": 0.25,
        "commands_per_second_measured": 0.25,
        "fades_on_time": 1,
    }
    assert {"softness", "depth", "width"} < report["strip"].keys()
    await stop(hass, clock)


async def test_a_scene_brings_back_the_new_controls(hass: HomeAssistant, clock: FakeTime) -> None:
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()
    await start(hass, lights_of(clock, 2), "Swell")
    await control(hass, DEPTH, 30)
    snapshot = {"scene_id": "calm", "snapshot_entities": ["light.shelf", DEPTH]}
    await hass.services.async_call("scene", "create", snapshot, blocking=True)
    await control(hass, DEPTH, 90)
    await call(hass, "fauxled.set_effect", effect="L-Rainbow")

    # Home Assistant sets everything of a scene at once, and leaves out what is unavailable. So the
    # first time, the depth can come too early.
    calm = {"entity_id": "scene.calm"}
    for _ in range(2):
        await hass.services.async_call("scene", "turn_on", calm, blocking=True)

    assert (attribute(hass, "effect"), attribute(hass, "depth")) == ("Swell", 30)
    await stop(hass, clock)
