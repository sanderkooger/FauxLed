"""Each lamp of a strip can be changed by itself, with Home Assistant's own actions (ADR 0023)."""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_component import async_update_entity

from fakes import FakeLight, FakeTime, add_lights, add_strip, call, control, keep_fading
from fauxled.catalogue import CATALOGUE


def members(hass: HomeAssistant) -> Any:
    strip = hass.states.get("light.shelf")
    assert strip is not None
    return strip.attributes["members"]


def level(hass: HomeAssistant, light: FakeLight) -> tuple[str, int | None]:
    state = hass.states.get(light.entity_id)
    assert state is not None
    return state.state, state.attributes.get("brightness")


async def by_hand(hass: HomeAssistant, light: FakeLight, **data: Any) -> None:
    """Do what the card does for one lamp, or Home Assistant's own dialog for it."""
    data = {"entity_id": light.entity_id, **data}
    await hass.services.async_call("light", "turn_on", data, blocking=True)


async def tap(hass: HomeAssistant, light: FakeLight) -> None:
    """Do what a tap on the lightbulb of one lamp does, on the card."""
    data = {"entity_id": light.entity_id}
    await hass.services.async_call("light", "toggle", data, blocking=True)


def shows(hass: HomeAssistant, light: FakeLight) -> dict[str, Any]:
    """Return what the light reports of itself: its brightness, and its colour or its white."""
    state = hass.states.get(light.entity_id)
    assert state is not None
    mode = state.attributes.get("color_mode")
    look = {"color_temp": "color_temp_kelvin", "xy": "xy_color"}.get(mode, "rgb_color")
    return {name: state.attributes.get(name) for name in ("brightness", look)}


async def stop(hass: HomeAssistant, clock: FakeTime) -> None:
    switching = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(30)
    await switching


# --- the attribute --------------------------------------------------------------------------------


async def test_the_strip_lists_its_lamps_in_their_order(hass: HomeAssistant) -> None:
    lights = [FakeLight(name) for name in ("c", "a", "b")]
    lights[0]._attr_name = "Spot 1"

    await add_strip(hass, *lights)

    assert members(hass) == [
        {"entity_id": "light.c", "name": "Spot 1"},
        {"entity_id": "light.a", "name": "a"},
        {"entity_id": "light.b", "name": "b"},
    ]


async def test_the_list_follows_another_name_and_tells_the_lamp_nothing(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)
    await call(hass, "light.turn_on")
    await clock.passes(2)
    told = len(light.calls)

    er.async_get(hass).async_update_entity("light.a", name="Reading lamp")
    await clock.passes(2)

    assert members(hass) == [{"entity_id": "light.a", "name": "Reading lamp"}]
    assert len(light.calls) == told
    await stop(hass, clock)


async def test_a_lamp_that_is_not_there_yet_is_listed_by_its_id(hass: HomeAssistant) -> None:
    here, late = FakeLight("here"), FakeLight("late")
    await add_lights(hass, here)
    await add_strip(hass, here, late)
    assert members(hass)[1] == {"entity_id": "light.late", "name": "light.late"}

    late._attr_name = "Late lamp"
    await add_lights(hass, late)
    assert members(hass)[1] == {"entity_id": "light.late", "name": "Late lamp"}

    hass.states.async_remove("light.late")
    await hass.async_block_till_done()
    assert members(hass)[1] == {"entity_id": "light.late", "name": "Late lamp"}


async def test_the_list_stays_out_of_the_history(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    strip = hass.states.get("light.shelf")
    assert strip is not None
    assert strip.state_info is not None
    assert "members" in strip.state_info["unrecorded_attributes"]


# --- the low end ----------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["readback", "send_only"])
@pytest.mark.parametrize("before", [None, 255], ids=["from_off", "from_full"])
@pytest.mark.parametrize(
    "look", [{"color_temp_kelvin": 3000}, {"rgb_color": (255, 160, 0)}], ids=["white", "colour"]
)
async def test_a_low_brightness_of_the_strip_is_that_of_a_lamp_told_directly(
    hass: HomeAssistant, clock: FakeTime, look: dict[str, Any], before: int | None, mode: str
) -> None:
    kinds = [("color_temp", "xy"), ("rgb",), ("rgbw",), ("rgbww",), ("xy",), ("hs",)]
    lamps = [FakeLight(f"lamp_{n}", clock, modes=kind) for n, kind in enumerate(kinds)]
    alone = FakeLight("alone", clock, modes=("color_temp", "xy"))  # not a part of the strip
    await add_lights(hass, *lamps, alone)
    await add_strip(hass, *lamps, delivery_mode=mode)

    for brightness in range(1, 6):
        if before is not None:
            await call(hass, "light.turn_on", effect="Solid", brightness=before, **look)
            await clock.passes(5)
        await call(hass, "light.turn_on", effect="Solid", brightness=brightness, **look)
        await clock.passes(5)
        await by_hand(hass, alone, brightness=brightness, **look)

        assert alone.last["brightness"] == brightness
        assert [lamp.last["brightness"] for lamp in lamps] == [brightness] * len(lamps)
        assert [level(hass, lamp) for lamp in lamps] == [("on", brightness)] * len(lamps)
        await stop(hass, clock)


# --- who has the last word ------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["readback", "send_only"])
async def test_plain_light_leaves_a_lamp_as_it_was_set(
    hass: HomeAssistant, clock: FakeTime, mode: str
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy")) for name in "ab"]
    await add_strip(hass, *lights, delivery_mode=mode)
    await call(hass, "light.turn_on", effect="Solid", brightness=200)
    await clock.passes(5)
    told = [len(light.calls) for light in lights]

    await by_hand(hass, lights[0], brightness_pct=20)
    await clock.passes(60)

    assert [len(light.calls) for light in lights] == [told[0] + 1, told[1]]  # the one by hand
    assert level(hass, lights[0]) == ("on", 51)

    data = {"entity_id": lights[0].entity_id}
    await hass.services.async_call("light", "turn_off", data, blocking=True)
    await clock.passes(60)

    assert [len(light.calls) for light in lights] == [told[0] + 2, told[1]]
    assert level(hass, lights[0])[0] == "off"

    # The brightness of the strip is for all of its lamps.
    await call(hass, "light.turn_on", brightness=100)
    await clock.passes(5)
    assert [level(hass, light) for light in lights] == [("on", 100), ("on", 100)]
    await stop(hass, clock)


@pytest.mark.parametrize("mode", ["readback", "send_only"])
@pytest.mark.parametrize("strip", ["on", "off"])
async def test_a_lamp_that_is_switched_by_itself_stays_like_that_and_comes_on_as_it_was(
    hass: HomeAssistant, clock: FakeTime, strip: str, mode: str
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy")) for name in "ab"]
    await add_strip(hass, *lights, delivery_mode=mode)
    await call(hass, "light.turn_on", effect="Solid", brightness=200, color_temp_kelvin=3000)
    await clock.passes(5)
    if strip == "off":
        await stop(hass, clock)
    told = [len(light.calls) for light in lights]

    for taps, state in enumerate(["off", "on"] if strip == "on" else ["on", "off", "on"], 1):
        await tap(hass, lights[0])
        await clock.passes(60)

        assert level(hass, lights[0])[0] == state
        assert [len(light.calls) for light in lights] == [told[0] + taps, told[1]]  # only the taps
    assert shows(hass, lights[0]) == {"brightness": 200, "color_temp_kelvin": 3000}

    seen = hass.states.get("light.shelf")
    assert seen is not None
    assert seen.state == strip  # which nobody has told anything
    await stop(hass, clock)


@pytest.mark.parametrize(
    ("chosen", "state"),
    [
        ({"color_temp_kelvin": 4000}, "on"),
        ({"color_temp_kelvin": 3000}, "on"),  # which the strip has already
        ({"brightness": 100}, "on"),
        ({"effect": "Solid"}, "off"),
        ({}, "off"),
    ],
    ids=["another_white", "the_same_white", "another_brightness", "solid", "nothing"],
)
async def test_what_is_chosen_for_the_strip_switches_on_a_lamp_that_was_switched_off(
    hass: HomeAssistant, clock: FakeTime, chosen: dict[str, Any], state: str
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy")) for name in "ab"]
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect="Solid", brightness=200, color_temp_kelvin=3000)
    await clock.passes(5)
    await tap(hass, lights[0])

    await call(hass, "light.turn_on", **chosen)
    await clock.passes(5)

    assert [level(hass, light)[0] for light in lights] == [state, "on"]
    await stop(hass, clock)


@pytest.mark.parametrize("effect", ["Runner Dark", "Runner Random"])
async def test_a_lamp_that_an_effect_has_left_dark_comes_on_as_faint_as_can_be(
    hass: HomeAssistant, clock: FakeTime, effect: str
) -> None:
    lights = [FakeLight(name, clock) for name in "abcde"]
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect=effect, brightness=200)
    await clock.passes(30)
    dark = [light for light in lights if level(hass, light)[0] == "off"]
    assert dark
    await stop(hass, clock)

    # The effect fades a lamp to its faintest light, and then switches it off (ADR 0027). A lamp
    # that is told no brightness goes on where it was. The guide says so, and what helps.
    for light in dark:
        await tap(hass, light)
        assert level(hass, light) == ("on", 1)


# What the dialog of a light can set, and what the light shows then. The strip has 200 and 3000 K.
BY_HAND: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "colour": ({"xy_color": (0.15, 0.06)}, {"brightness": 200, "xy_color": (0.15, 0.06)}),
    "white": ({"color_temp_kelvin": 5000}, {"brightness": 200, "color_temp_kelvin": 5000}),
    "brightness": ({"brightness": 51}, {"brightness": 51, "color_temp_kelvin": 3000}),
    "colour_and_brightness": (
        {"xy_color": (0.6, 0.3), "brightness": 20},
        {"brightness": 20, "xy_color": (0.6, 0.3)},
    ),
}


@pytest.mark.parametrize("mode", ["readback", "send_only"])
@pytest.mark.parametrize(("data", "look"), BY_HAND.values(), ids=BY_HAND)
async def test_plain_light_leaves_everything_that_a_lamp_was_set_to(
    hass: HomeAssistant, clock: FakeTime, data: dict[str, Any], look: dict[str, Any], mode: str
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy"), latency=0.3) for name in "ab"]
    entry = await add_strip(hass, *lights, delivery_mode=mode)
    plain = {"effect": "Solid", "brightness": 200, "color_temp_kelvin": 3000}
    switching = hass.async_create_task(call(hass, "light.turn_on", **plain))
    await clock.passes(5)
    await switching

    setting = hass.async_create_task(by_hand(hass, lights[0], **data))
    await clock.passes(1)
    await setting
    told = [len(light.calls) for light in lights]

    async def is_left_alone(why: str) -> None:
        await clock.passes(5)
        assert [len(light.calls) for light in lights] == told, why
        assert shows(hass, lights[0]) == look, why
        assert shows(hass, lights[1]) == {"brightness": 200, "color_temp_kelvin": 3000}, why

    await clock.passes(600)
    await is_left_alone("10 minutes of frames")

    lights[0].async_write_ha_state()  # as after a poll: once the same,
    lights[0]._attr_extra_state_attributes = {"rssi": -60}
    lights[0].async_write_ha_state()  # and once with something else
    await is_left_alone("the lamp has reported its state")

    await async_update_entity(hass, "light.shelf")
    await async_update_entity(hass, lights[0].entity_id)
    entry.runtime_data.async_tell()
    await is_left_alone("the state of the strip was refreshed")

    await call(hass, "light.turn_on")
    await is_left_alone("the strip was switched on, which it is already")
    await call(hass, "light.turn_on", effect="Solid")
    await is_left_alone("an effect has no colour and no brightness, so nobody has chosen those")
    await control(hass, "select.shelf_palette", "Party")
    await control(hass, "number.shelf_intensity", 7)
    await is_left_alone("something was changed that plain light does not use")
    await stop(hass, clock)


@pytest.mark.parametrize("mode", ["readback", "send_only"])
@pytest.mark.parametrize(
    ("chosen", "look", "commands"),
    [
        # What is chosen for the strip, what the lamp shows then, and what it is told for that.
        (
            {"color_temp_kelvin": 3000},
            {"brightness": 51, "color_temp_kelvin": 3000},
            [{"color_temp_kelvin": 3000, "transition": 0}],
        ),
        (
            {"brightness": 200},
            {"brightness": 200, "xy_color": (0.15, 0.06)},
            [{"brightness": 200, "transition": 0.75}],
        ),
        (
            {"effect": "Solid", "color_temp_kelvin": 3000, "brightness": 200},  # as in a scene
            {"brightness": 200, "color_temp_kelvin": 3000},
            [
                {"color_temp_kelvin": 3000, "transition": 0},
                {"brightness": 200, "transition": 0.75},
            ],
        ),
    ],
    ids=["white", "brightness", "both"],
)
async def test_a_lamp_takes_what_is_chosen_for_the_strip_once_more(
    hass: HomeAssistant,
    clock: FakeTime,
    chosen: dict[str, Any],
    look: dict[str, Any],
    commands: list[dict[str, Any]],
    mode: str,
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy")) for name in "ab"]
    await add_strip(hass, *lights, delivery_mode=mode)
    await call(hass, "light.turn_on", color_temp_kelvin=3000, brightness=200)
    await clock.passes(5)
    await by_hand(hass, lights[0], xy_color=(0.15, 0.06), brightness=51)
    for light in lights:
        light.calls.clear()

    # The strip has all of that already. A light group of Home Assistant would pass it on as well.
    await call(hass, "light.turn_on", **chosen)
    await clock.passes(5)

    assert shows(hass, lights[0]) == look
    assert shows(hass, lights[1]) == {"brightness": 200, "color_temp_kelvin": 3000}
    # The strip does not ask which of them were changed by hand. All are told, and only once.
    assert [[one.data for one in light.calls] for light in lights] == [commands, commands]
    await stop(hass, clock)


async def test_a_colour_that_is_chosen_once_more_reaches_every_lamp_too(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight(name, clock) for name in "ab"]
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on", rgb_color=(255, 0, 0))
    await clock.passes(2)

    for service, field in (("light.turn_on", "rgb_color"), ("fauxled.set_colors", "color1")):
        await by_hand(hass, lights[0], rgb_color=(0, 0, 255))
        await call(hass, service, **{field: [255, 0, 0]})
        await clock.passes(2)

        assert [light.rgb_color for light in lights] == [(255, 0, 0)] * 2, service
    await stop(hass, clock)


async def test_an_effect_is_not_disturbed_by_what_the_strip_has_already(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight(name, clock) for name in "ab"]
    await add_strip(hass, *lights)
    look = {"effect": "Runner Dark", "rgb_color": [255, 0, 0], "brightness": 200}
    await call(hass, "light.turn_on", **look)
    await clock.passes(9.9)
    paces = [[one.at for one in light.calls[-3:]] for light in lights]

    await call(hass, "light.turn_on", **look)
    await clock.passes(0.05)

    assert [[one.at for one in light.calls[-3:]] for light in lights] == paces
    await stop(hass, clock)


async def test_the_strip_takes_back_what_it_changes_and_nothing_else(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    # The lamp is slow, so it cannot take every frame of a fade that is too long for it.
    light = FakeLight("a", clock, modes=("color_temp", "xy"), latency=0.3)
    entry = await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Solid", brightness=200, color_temp_kelvin=3000)
    await clock.passes(5)

    async def dialog(**data: Any) -> None:
        setting = hass.async_create_task(by_hand(hass, light, **data))
        await clock.passes(1)
        await setting

    blue = {"xy_color": (0.15, 0.06)}
    await dialog(**blue, brightness=51)
    await call(hass, "light.turn_on", brightness=100, transition=12)
    await clock.passes(14)
    assert shows(hass, light) == {"brightness": 100, **blue}

    await dialog(brightness=51)
    await call(hass, "light.turn_on", color_temp_kelvin=4000, transition=12)
    await clock.passes(14)
    assert shows(hass, light) == {"brightness": 51, "color_temp_kelvin": 4000}
    [fixture] = entry.runtime_data.fixtures
    assert fixture.dropped  # so some of the frames had to be sent again

    await stop(hass, clock)


@pytest.mark.parametrize("what", ["off and on", "an effect", "a restart", "another delivery mode"])
async def test_nothing_remembers_what_a_lamp_was_set_to(
    hass: HomeAssistant, clock: FakeTime, what: str
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy")) for name in "ab"]
    entry = await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect="Solid", brightness=200, color_temp_kelvin=3000)
    await clock.passes(5)
    await by_hand(hass, lights[0], xy_color=(0.15, 0.06), brightness=51)

    if what == "off and on":
        await stop(hass, clock)
        await call(hass, "light.turn_on")
    elif what == "an effect":
        await call(hass, "light.turn_on", effect="Runner Wave")
        await clock.passes(10)
        await call(hass, "light.turn_on", effect="Solid")
    elif what == "a restart":  # which sets up all entries anew, and so does another list of lights
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    else:
        await control(hass, "select.shelf_delivery_mode", "send_only")
    await clock.passes(5)

    # So this is how all lamps get the same look again.
    plain = {"brightness": 200, "color_temp_kelvin": 3000}
    assert [shows(hass, light) for light in lights] == [plain, plain]
    await stop(hass, clock)


async def test_a_lamp_can_have_its_own_colour_while_its_strip_is_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy")) for name in "ab"]
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect="Solid", brightness=200, color_temp_kelvin=3000)
    await clock.passes(5)
    await stop(hass, clock)
    told = [len(light.calls) for light in lights]

    await by_hand(hass, lights[0], xy_color=(0.15, 0.06), brightness=51)
    await clock.passes(600)

    assert shows(hass, lights[0]) == {"brightness": 51, "xy_color": (0.15, 0.06)}
    assert [len(light.calls) for light in lights] == [told[0] + 1, told[1]]

    await call(hass, "light.turn_on")  # and then it is a part of the strip again
    await clock.passes(5)
    assert shows(hass, lights[0]) == {"brightness": 200, "color_temp_kelvin": 3000}
    await stop(hass, clock)


async def test_a_lamp_can_be_on_while_its_strip_is_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight(name, clock) for name in "ab"]
    await add_strip(hass, *lights)

    await by_hand(hass, lights[0], brightness_pct=20)
    await clock.passes(60)

    assert level(hass, lights[0]) == ("on", 51)
    assert [len(light.calls) for light in lights] == [1, 0]
    strip = hass.states.get("light.shelf")
    assert strip is not None
    assert strip.state == "off"


@pytest.mark.parametrize("effect", ["Aurora (native)", "Candle", "Runner Dark", "Runner Random"])
async def test_an_effect_that_dims_the_lamps_takes_a_lamp_back(
    hass: HomeAssistant, clock: FakeTime, effect: str
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy")) for name in "abcde"]
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect=effect, brightness=255)
    await clock.passes(20)

    await by_hand(hass, lights[0], brightness_pct=1)
    told = len(lights[0].calls)
    await clock.passes(30)

    assert any("brightness" in one.data for one in lights[0].calls[told:])
    assert level(hass, lights[0]) != ("on", 3)
    await stop(hass, clock)


@pytest.mark.parametrize("mode", ["readback", "send_only"])
@pytest.mark.parametrize("effect", [one.name for one in CATALOGUE.values() if one.name != "Solid"])
async def test_every_effect_takes_the_lamps_whatever_they_were_set_to(
    hass: HomeAssistant, clock: FakeTime, effect: str, mode: str
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp", "xy")) for name in "abcde"]
    await add_strip(hass, *lights, delivery_mode=mode)
    await call(hass, "light.turn_on", effect="Solid", brightness=255, color_temp_kelvin=3000)
    await clock.passes(5)
    green = {"xy_color": (0.17, 0.7)}  # which is in none of them
    for light in lights:
        await by_hand(hass, light, **green, brightness=2)
        assert shows(hass, light) == {"brightness": 2, **green}

    await call(hass, "light.turn_on", effect=effect)
    await clock.passes(20)
    for light in lights:
        look = shows(hass, light)
        assert look["brightness"] != 2
        assert look.get("xy_color") != green["xy_color"]

    told = len(lights[0].calls)
    await by_hand(hass, lights[0], **green)
    await clock.passes(60)
    assert len(lights[0].calls) > told + 1
    # An effect sends only what it changes (S5), and a flame has one colour as long as nobody
    # chooses a second one. So this is the only one that leaves the colour as it is.
    is_green = shows(hass, lights[0]).get("xy_color") == green["xy_color"]
    assert is_green == (effect == "Candle")
    await stop(hass, clock)


@pytest.mark.parametrize("effect", ["Solid", "Runner Wave"])
async def test_colours_alone_leave_the_brightness_and_switch_the_lamp_on(
    hass: HomeAssistant, clock: FakeTime, effect: str
) -> None:
    light = FakeLight("a", clock, modes=("xy",))
    await add_strip(hass, light)
    await call(hass, "light.turn_on", brightness=255)
    await keep_fading(hass)
    if effect == "Runner Wave":
        await call(hass, "light.turn_on", effect=effect)
    await clock.passes(3)

    await by_hand(hass, light, brightness_pct=20)
    told = len(light.calls)
    await clock.passes(5)

    # Only what changes is sent (S5), and in both of them that is never the brightness.
    assert len(light.calls) > told
    assert not any("brightness" in one.data for one in light.calls[told:])
    assert level(hass, light) == ("on", 51)

    data = {"entity_id": light.entity_id}
    await hass.services.async_call("light", "turn_off", data, blocking=True)
    await clock.passes(5)
    assert level(hass, light)[0] == "on"

    await call(hass, "light.turn_on", brightness=100)
    await clock.passes(5)
    assert level(hass, light) == ("on", 100)
    await stop(hass, clock)
