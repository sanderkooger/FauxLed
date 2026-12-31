"""All bulbs of a strip show the same warm white, whatever they had before (S1, S4, ADR 0010).

The strip is one that did not: five bulbs of IKEA over Matter, which are two models. Tests of what a
light is told are in test_runtime.py. These ask what somebody in the room sees.
"""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from fakes import FakeTime, MatterBulb, add_strip, call, point
from fauxled.color import RGB, rgb_to_xy

WARM = 2000  # kelvin

pytestmark = pytest.mark.parametrize("mode", ["readback", "send_only"])


@pytest.fixture(params=[False, True], ids=["fades_both", "fades_one_thing_at_a_time"])
def bulbs(request: pytest.FixtureRequest, clock: FakeTime) -> list[MatterBulb]:
    """Four bulbs of one model, and one that answers later and reports other temperatures."""
    four = [MatterBulb(f"gu10_575lm_{n}", clock, one_fade=request.param) for n in (1, 3, 4, 5)]
    other = MatterBulb("gu10_470lm", clock, latency=0.11, one_fade=request.param, steps=8)
    return [*four, other]


async def tell(
    hass: HomeAssistant, clock: FakeTime, service: str, seconds: float = 5, **data: Any
) -> None:
    """Call a service of the strip, and give the bulbs the time to follow."""
    calling = hass.async_create_task(call(hass, service, **data))
    await clock.passes(seconds)
    await calling


def seen(bulbs: list[MatterBulb]) -> set[tuple[float, ...] | None]:
    """Return the different colours that one sees; None is a bulb that is off."""
    return {bulb.seen for bulb in bulbs}


@pytest.mark.parametrize("fade", [{}, {"transition": 2}], ids=["softly", "in_two_seconds"])
async def test_a_strip_comes_on_in_one_white_after_an_effect(
    hass: HomeAssistant,
    clock: FakeTime,
    bulbs: list[MatterBulb],
    mode: str,
    fade: dict[str, float],
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", effect="Runner Wave", brightness=38)
    assert len(seen(bulbs)) == 5
    await tell(hass, clock, "light.turn_off")  # so each of them goes off in another colour
    assert seen(bulbs) == {None}

    look = {"color_temp_kelvin": WARM, **fade}
    switching = hass.async_create_task(call(hass, "light.turn_on", **look))
    others = []
    for moment in range(100):
        await clock.passes(0.03)
        others += [moment * 0.03] if seen(bulbs) - {None, point(WARM)} else []
    await switching

    # A bulb has to be on before it hears of its colour (ADR 0003). So one sees what it had before,
    # but only until it has answered these two, and no other colour on the way.
    assert max(others) < 0.3
    assert seen(bulbs) == {point(WARM)}
    assert {bulb.brightness for bulb in bulbs} == {38}


@pytest.mark.parametrize("since", [0.05, 0.1], ids=["with_the_colour_on_its_way", "fading"])
async def test_a_strip_that_is_coming_on_gets_there_if_an_effect_begins(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[MatterBulb], mode: str, since: float
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", since, color_temp_kelvin=WARM, brightness=200)

    # The effect comes to one bulb after the other. The last one waits for 40 seconds.
    await call(hass, "number.set_value", entity_id="number.shelf_seconds_per_spot", value=10)
    await tell(hass, clock, "light.turn_on", 2, effect="Runner Wave")

    assert {bulb.brightness for bulb in bulbs} == {200}
    assert [bulb.seen for bulb in bulbs[1:]] == [point(WARM)] * 4
    assert bulbs[0].seen != point(WARM)


async def test_warm_white_takes_the_place_of_an_effect(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[MatterBulb], mode: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", effect="Runner Wave", brightness=38)
    assert len(seen(bulbs)) == 5

    await tell(hass, clock, "light.turn_on", color_temp_kelvin=WARM)

    assert seen(bulbs) == {point(WARM)}


async def test_another_white_and_another_brightness_at_once(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[MatterBulb], mode: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", color_temp_kelvin=6000, brightness=200)

    await tell(hass, clock, "light.turn_on", color_temp_kelvin=WARM, brightness=38)

    assert seen(bulbs) == {point(WARM)}
    assert {bulb.brightness for bulb in bulbs} == {38}


async def test_a_colour_ends_up_the_same_in_all_bulbs_too(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[MatterBulb], mode: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", rgb_color=(255, 0, 0), brightness=38)

    # The colours between these two are darker, so the brightness changes until the end as well.
    await tell(hass, clock, "light.turn_on", rgb_color=(0, 255, 0))

    green = tuple(round(part, 4) for part in rgb_to_xy(RGB(0, 255, 0)))
    assert seen(bulbs) == {green}
    assert {bulb.xy_color for bulb in bulbs} == {green}
    assert {bulb.brightness for bulb in bulbs} == {38}


@pytest.mark.parametrize("seconds", [0, 60], ids=["at_once", "after_a_minute"])
async def test_a_bulb_that_was_without_power_gets_the_white_of_the_others(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[MatterBulb], mode: str, seconds: float
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", color_temp_kelvin=WARM, brightness=38)

    bulbs[1].goes(available=False)
    await clock.passes(seconds)
    bulbs[1].gets_power()  # and with it the white that it always comes on with
    bulbs[1].goes(available=True)
    assert len(seen(bulbs)) == 2
    await clock.passes(3)

    assert seen(bulbs) == {point(WARM)}
    assert {bulb.brightness for bulb in bulbs} == {38}


@pytest.mark.parametrize("seconds", [0.3, 5, 40])
async def test_a_bulb_that_took_no_commands_gets_the_white_of_the_others(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[MatterBulb], mode: str, seconds: float
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", effect="Runner Wave", brightness=38)
    await tell(hass, clock, "light.turn_off")

    bulbs[2].error = HomeAssistantError("Channel is closed")
    await tell(hass, clock, "light.turn_on", seconds, color_temp_kelvin=WARM)
    assert bulbs[2].seen is None
    bulbs[2].error = None
    await clock.passes(35)  # the longest pause between two attempts is 30 seconds

    assert seen(bulbs) == {point(WARM)}
    assert {bulb.brightness for bulb in bulbs} == {38}


@pytest.mark.parametrize("own", [{"xy_color": (0.3, 0.6)}, {"color_temp_kelvin": 2702}])
async def test_choosing_warm_white_once_more_reaches_a_bulb_that_has_another_colour(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[MatterBulb], mode: str, own: dict[str, Any]
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", color_temp_kelvin=WARM, brightness=38)
    by_hand = {"entity_id": bulbs[3].entity_id, **own}
    setting = hass.async_create_task(hass.services.async_call("light", "turn_on", by_hand, True))
    await clock.passes(5)
    await setting
    assert len(seen(bulbs)) == 2

    await tell(hass, clock, "light.turn_on", color_temp_kelvin=WARM)

    assert seen(bulbs) == {point(WARM)}
    assert {bulb.color_mode for bulb in bulbs} == {"color_temp"}


async def test_a_bulb_may_report_another_temperature_than_it_was_told(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[MatterBulb], mode: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", color_temp_kelvin=WARM, brightness=38)
    assert {bulb.color_temp_kelvin for bulb in bulbs} == {2000, 2016}
    told = [bulb.calls for bulb in bulbs]
    whites = [[call.data.get("color_temp_kelvin") for call in calls] for calls in told]
    assert whites == whites[:1] * 5
    before = [len(calls) for calls in told]

    bulbs[4].async_write_ha_state()
    await clock.passes(600)

    # What a bulb reports is no reason to tell it more.
    assert [len(calls) for calls in told] == before
    assert seen(bulbs) == {point(WARM)}
