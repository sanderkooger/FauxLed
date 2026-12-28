"""Each lamp of a strip can be changed by itself, with Home Assistant's own actions (ADR 0023)."""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from fakes import FakeLight, FakeTime, add_lights, add_strip, call, keep_fading


def members(hass: HomeAssistant) -> Any:
    strip = hass.states.get("light.shelf")
    assert strip is not None
    return strip.attributes["members"]


def level(hass: HomeAssistant, light: FakeLight) -> tuple[str, int | None]:
    state = hass.states.get(light.entity_id)
    assert state is not None
    return state.state, state.attributes.get("brightness")


async def by_hand(hass: HomeAssistant, light: FakeLight, **data: Any) -> None:
    """Do what the card does for one lamp."""
    data = {"entity_id": light.entity_id, **data}
    await hass.services.async_call("light", "turn_on", data, blocking=True)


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
