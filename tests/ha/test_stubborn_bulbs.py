"""Bulbs that answer every command, and do not always do what they were told (S6, S8, ADR 0003).

On 31 December 2026, five of them had taken every command and said that they were off, and two were
still lit, in purple and in blue. `Kajplats` in fakes.py is the model of such a bulb. So this is
about what a bulb is told while it is off, what is under way when it is switched off, and what
becomes of a command that it has only answered.
"""

import logging
from collections.abc import Awaitable, Callable
from itertools import pairwise
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry, entity_registry
from homeassistant.setup import async_setup_component

from custom_components.fauxled.runtime import Runtime
from fakes import FakeLight, FakeTime, Kajplats, add_strip, call, control, point
from fauxled.catalogue import CATALOGUE
from fauxled.color import RGB, rgb_to_xy
from harness import get_diagnostics_for_config_entry
from test_delivery_mode import Silent
from test_warm_white import seen, tell

WARM = 2000  # kelvin
EFFECTS = [spec.name for spec in CATALOGUE.values() if spec.name != "Solid"]
PACE, INTENSITY = "number.shelf_seconds_per_spot", "number.shelf_intensity"

both_modes = pytest.mark.parametrize("mode", ["readback", "send_only"])


@pytest.fixture
def bulbs(clock: FakeTime) -> list[Kajplats]:
    """Return the five spots that all of this is about. One is another model, and slower."""
    four = [Kajplats(f"gu10_575lm_{n}", clock) for n in (1, 3, 4, 5)]
    return [*four, Kajplats("gu10_470lm", clock, latency=0.11, steps=8)]


def xy(*color: int) -> tuple[float, ...]:
    return tuple(round(part, 4) for part in rgb_to_xy(RGB(*color)))


def told(light: FakeLight, since: int = 0) -> list[tuple[str, dict[str, Any]]]:
    return [(one.service, one.data) for one in light.calls[since:]]


def looks(light: FakeLight, since: int = 0) -> list[dict[str, Any]]:
    """Return the data of what a light was told, which is never to switch off."""
    assert {one.service for one in light.calls[since:]} <= {"turn_on"}
    return [one.data for one in light.calls[since:]]


def pauses(light: FakeLight, service: str, data: dict[str, Any]) -> list[int]:
    """Return the seconds from each of these commands to the next, in whole ones."""
    times = [one.at for one in light.calls if (one.service, one.data) == (service, data)]
    return [round(b - a) for a, b in pairwise(times)]


def forget(lights: list[Kajplats]) -> None:
    for light in lights:
        light.calls.clear()


async def by_hand(hass: HomeAssistant, clock: FakeTime, light: FakeLight, **data: Any) -> None:
    """Use Home Assistant's own action for a single bulb."""
    service = data.pop("service", "turn_on")
    data = {"entity_id": light.entity_id, **data}
    setting = hass.async_create_task(hass.services.async_call("light", service, data, True))
    await clock.passes(0.5)
    await setting


# --- on first, then the colour, and then the brightness -------------------------------------------


@both_modes
@pytest.mark.parametrize(
    ("look", "color"),
    [
        ({"color_temp_kelvin": WARM}, {"color_temp_kelvin": WARM}),
        ({"rgb_color": (0, 0, 255)}, {"xy_color": xy(0, 0, 255)}),
    ],
    ids=["white", "colour"],
)
async def test_a_bulb_is_on_before_it_is_told_a_colour(
    hass: HomeAssistant,
    clock: FakeTime,
    bulbs: list[Kajplats],
    mode: str,
    look: dict[str, Any],
    color: dict[str, Any],
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)

    await tell(hass, clock, "light.turn_on", brightness=38, **look)

    for bulb in bulbs:
        assert looks(bulb) == [
            {},
            {**color, "transition": 0},
            {"brightness": 38, "transition": 0.75},
        ]
        on, colored, dimmed = bulb.calls
        # Each of them waits until the last one is answered, and no longer. A colour takes two
        # commands of Matter.
        assert colored.at - on.at == pytest.approx(bulb.latency)
        assert dimmed.at - colored.at == pytest.approx(2 * bulb.latency)
    assert len(seen(bulbs)) == 1
    assert {(bulb.brightness, bulb.most_busy, len(bulb.mistakes)) for bulb in bulbs} == {(38, 1, 0)}


async def test_a_bulb_does_not_wait_for_the_next_tick_if_the_first_one_was_never_sent(
    hass: HomeAssistant,
    clock: FakeTime,
    bulbs: list[Kajplats],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = await lit(hass, clock, *bulbs, brightness=200)
    await control(hass, PACE, 10)
    in_worker = runtime._in_worker

    async def slowly(function: Any, *args: Any) -> Any:
        result = await in_worker(function, *args)
        if function == runtime._planned:
            await clock.sleep(0.05)
        return result

    monkeypatch.setattr(runtime, "_in_worker", slowly)

    # An automation can do both at once. Then the first tick of the effect is worked out in vain.
    await tell(hass, clock, "light.turn_on", 0.02, effect="Runner Wave", brightness=38)
    await tell(hass, clock, "fauxled.set_palette", 1, palette="Christmas")

    # The effect begins with this bulb. All others wait for their turn, so they stay as they are.
    first, *others = bulbs
    assert (first.brightness, first.color_mode) == (38, "xy")
    assert {(bulb.brightness, bulb.color_mode) for bulb in others} == {(200, "color_temp")}


@both_modes
async def test_black_switches_the_bulbs_off_and_another_colour_brings_them_back(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], mode: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", rgb_color=(255, 0, 0), brightness=38)
    forget(bulbs)
    bulbs[1].misses = ["turn_off"]

    # The strip is on all the time, and black is what it shows.
    await tell(hass, clock, "light.turn_on", 10, rgb_color=(0, 0, 0))
    assert seen(bulbs) == {None}
    off = ("turn_off", {"transition": 0.75})
    assert [told(bulb) for bulb in bulbs[:3]] == [[off], [off, ("turn_off", {})], [off]]

    forget(bulbs)
    await tell(hass, clock, "light.turn_on", rgb_color=(0, 0, 255))
    assert seen(bulbs) == {xy(0, 0, 255)}
    for bulb in bulbs:
        on, color, dimmed = looks(bulb)
        assert (on, color) == ({}, {"xy_color": xy(0, 0, 255), "transition": 0})
        assert dimmed == {"brightness": 38, "transition": 0.75}
        assert bulb.mistakes == []


async def test_a_bulb_that_does_not_come_on_gets_no_colour(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    late = bulbs[2]
    late.misses = ["turn_on"] * 3  # it answers these, and stays off
    await add_strip(hass, *bulbs)

    await tell(hass, clock, "light.turn_on", 3, color_temp_kelvin=WARM, brightness=38)
    assert looks(late) == [{}, {}]
    assert seen(bulbs) == {None, point(WARM)}
    await clock.passes(10)

    assert pauses(late, "turn_on", {}) == [1, 2, 4]
    assert looks(late, 4) == [
        {"color_temp_kelvin": WARM, "transition": 0},
        {"brightness": 38, "transition": 0.75},
    ]
    assert seen(bulbs) == {point(WARM)}
    assert not any(bulb.mistakes for bulb in bulbs)


async def test_send_only_does_not_wait_for_ever_until_a_bulb_is_on(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = Silent("a", clock)
    await add_strip(hass, light, delivery_mode="send_only")

    await call(hass, "light.turn_on", rgb_color=(255, 0, 0))
    await clock.passes(1.9)

    assert looks(light) == [
        {},
        {"rgb_color": (255, 0, 0), "transition": 0},
        {"brightness": 255, "transition": 0.75},
    ]
    assert light.calls[1].at - light.calls[0].at == pytest.approx(1)


@both_modes
@pytest.mark.parametrize("says", ["on", "off"])
@pytest.mark.parametrize("effect", ["Solid", "Runner Wave"])
async def test_a_bulb_that_is_back_is_switched_on_first_whatever_it_says(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], mode: str, says: str, effect: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", 5.3, effect=effect, brightness=38)
    back = bulbs[1]
    back.goes(available=False)
    await clock.passes(30)
    back.gets_power()
    back._attr_is_on = says == "on"
    before = len(back.calls)

    back.goes(available=True)
    await clock.passes(3)

    on, color, level, *_ = looks(back, before)
    assert (on, color["transition"], color.keys() & {"brightness"}) == ({}, 0, set())
    assert level["brightness"] == 38
    assert not back.mistakes


@both_modes
async def test_a_bulb_that_was_switched_off_by_hand_is_told_everything(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], mode: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", color_temp_kelvin=WARM, brightness=38)
    await by_hand(hass, clock, bulbs[0], service="turn_off")
    await clock.passes(60)
    assert bulbs[0].seen is None
    forget(bulbs)

    await tell(hass, clock, "light.turn_on", brightness=100)

    fading = {"brightness": 100, "transition": 0.75}
    assert looks(bulbs[0]) == [{}, {"color_temp_kelvin": WARM, "transition": 0}, fading]
    assert [looks(bulb) for bulb in bulbs[1:]] == [[fading]] * 4  # which are on
    assert not any(bulb.mistakes for bulb in bulbs)


async def test_a_strip_that_comes_up_from_dark_begins_as_faint_as_it_can(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    await add_strip(hass, *bulbs)

    look = {"color_temp_kelvin": WARM, "brightness": 200, "transition": 5}
    await tell(hass, clock, "light.turn_on", 10, **look)

    for bulb in bulbs:
        assert looks(bulb) == [
            {},
            {"color_temp_kelvin": WARM, "transition": 0},
            {"brightness": 1, "transition": 0},
            {"brightness": 200, "transition": 5},
        ]
    assert not any(bulb.mistakes for bulb in bulbs)


@both_modes
@pytest.mark.parametrize("pace", [0.5, 1, 3.7])
async def test_whatever_happens_in_an_evening_no_bulb_gets_a_colour_while_it_is_off(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], mode: str, pace: float
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)

    async def all_is_well(after: str) -> None:
        assert [one for bulb in bulbs for one in bulb.mistakes] == [], after

    for number, effect in enumerate(EFFECTS):
        await tell(hass, clock, "light.turn_on", 0.3 * number, effect=effect)
        await control(hass, PACE, pace)
        await clock.passes(7.3)
        await call(hass, "fauxled.set_palette", palette="Party")
        await clock.passes(2.6)
        await all_is_well(effect)
        await by_hand(hass, clock, bulbs[number % 5], service="toggle")
        bulbs[number % 5].mistakes.clear()  # because Home Assistant does not wait for a fade
        await tell(hass, clock, "light.turn_on", 0.4, color_temp_kelvin=WARM, brightness=38)
        await tell(hass, clock, "light.turn_on", 0.2 + number, effect=EFFECTS[number - 1])
        await tell(hass, clock, "light.turn_off", 3)
        await all_is_well(f"{effect}, and off")
        assert seen(bulbs) == {None}
        await tell(hass, clock, "light.turn_on", 0.3 * number, rgb_color=(0, 0, 255))
        await tell(hass, clock, "light.turn_off", 0.7)
        await tell(hass, clock, "light.turn_on", 5, color_temp_kelvin=WARM, brightness=38)
        await all_is_well(f"{effect}, and plain light")
        assert seen(bulbs) == {point(WARM)}
        assert {bulb.brightness for bulb in bulbs} == {38}
        await tell(hass, clock, "light.turn_off", 0.6 + 0.3 * number)
    await clock.passes(5)
    await all_is_well("the evening")
    assert seen(bulbs) == {None}


@pytest.mark.parametrize("latency", [0.3, 0.6])
@pytest.mark.parametrize("pace", [0.5, 1])
@pytest.mark.parametrize("effect", EFFECTS)
async def test_an_effect_that_is_too_quick_for_the_bulbs_does_not_confuse_them(
    hass: HomeAssistant, clock: FakeTime, effect: str, pace: float, latency: float
) -> None:
    # A colour with a brightness takes them twice that, and so more than a tick.
    bulbs = [Kajplats(f"slow_{n}", clock, latency=latency) for n in range(5)]
    await add_strip(hass, *bulbs)
    await tell(hass, clock, "light.turn_on", 0.1, effect=effect)
    await control(hass, PACE, pace)
    await clock.passes(17)

    await tell(hass, clock, "light.turn_on", 12, color_temp_kelvin=WARM, brightness=38)

    assert (seen(bulbs), {bulb.brightness for bulb in bulbs}) == ({point(WARM)}, {38})
    await tell(hass, clock, "light.turn_on", 7.7, effect=effect)
    await tell(hass, clock, "light.turn_off", 12)
    assert seen(bulbs) == {None}
    assert [one for bulb in bulbs for one in bulb.mistakes] == []


# --- one thing at a time, and only the latest -----------------------------------------------------


async def lit(hass: HomeAssistant, clock: FakeTime, *lights: FakeLight, **look: Any) -> Runtime:
    """Have a strip show plain light, and forget how it got there."""
    entry = await add_strip(hass, *lights)
    look = {"color_temp_kelvin": 6000, "brightness": 200, **look}
    await tell(hass, clock, "light.turn_on", 12, **look)
    for light in lights:
        light.calls.clear()
    runtime: Runtime = entry.runtime_data
    return runtime


@pytest.mark.parametrize(
    ("change", "commands"),
    [
        (
            {"color_temp_kelvin": WARM, "brightness": 38, "transition": 2},
            [{"color_temp_kelvin": WARM, "transition": 1}, {"brightness": 38, "transition": 1}],
        ),
        ({"color_temp_kelvin": WARM}, [{"color_temp_kelvin": WARM, "transition": 0.75}]),
        ({"brightness": 38, "transition": 4}, [{"brightness": 38, "transition": 4}]),
        (
            # From a white to a colour, there is nothing to fade over (S4).
            {"rgb_color": (0, 0, 255), "brightness": 38, "transition": 2},
            [{"xy_color": xy(0, 0, 255), "transition": 0}, {"brightness": 38, "transition": 2}],
        ),
        (
            {"color_temp_kelvin": WARM, "brightness": 38, "transition": 0},
            [{"color_temp_kelvin": WARM, "brightness": 38, "transition": 0}],
        ),
    ],
    ids=["both", "white", "brightness", "white_to_colour", "at_once"],
)
async def test_plain_light_tells_a_bulb_once_what_has_changed(
    hass: HomeAssistant,
    clock: FakeTime,
    bulbs: list[Kajplats],
    change: dict[str, Any],
    commands: list[dict[str, Any]],
) -> None:
    await lit(hass, clock, *bulbs)

    await tell(hass, clock, "light.turn_on", 600, **change)

    for bulb in bulbs:
        assert looks(bulb) == commands
        for one, other in pairwise(bulb.calls):  # no fade is cut short by the next one
            assert other.at >= one.at + one.data["transition"]
        assert bulb.most_busy == 1
    assert len(seen(bulbs)) == 1


async def test_plain_light_that_stands_still_does_not_count_frames(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    runtime = await lit(hass, clock, *bulbs)
    before = [(one.sent, one.skipped, one.dropped) for one in runtime.fixtures]

    await clock.passes(600)

    assert [(one.sent, one.skipped, one.dropped) for one in runtime.fixtures] == before
    assert {one.dropped for one in runtime.fixtures} == {0}


async def test_a_slow_bulb_only_gets_the_latest_of_many_colours(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    bulb = Kajplats("a", clock, latency=1)  # so a colour takes it two seconds
    await lit(hass, clock, bulb, color_temp_kelvin=2200)

    for kelvin in range(2300, 5000, 100):
        await call(hass, "light.turn_on", color_temp_kelvin=kelvin)
        await clock.passes(0.1)
    await clock.passes(10)

    whites = [data["color_temp_kelvin"] for data in looks(bulb)]
    assert len(whites) == 3
    assert whites == sorted(whites)
    assert (whites[0], whites[-1]) == (2300, 4900)
    assert bulb.most_busy == 1


@both_modes
async def test_no_light_gets_more_than_ten_commands_in_a_second(
    hass: HomeAssistant, clock: FakeTime, mode: str
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light, delivery_mode=mode, frame_rate=60)
    await call(hass, "light.turn_on")
    await clock.passes(3)
    light.calls.clear()

    for number in range(120):
        await call(hass, "light.turn_on", rgb_color=(255, 2 * number, 0), transition=0)
        await clock.passes(1 / 60)
    await clock.passes(1)

    assert 15 <= len(light.calls) <= 21
    assert min(b.at - a.at for a, b in pairwise(light.calls)) >= 0.099
    assert light.rgb_color == (255, 238, 0)


async def test_what_is_chosen_meanwhile_takes_the_place_of_what_a_bulb_has_yet_to_hear(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    bulb = Kajplats("a", clock, latency=0.6)
    await add_strip(hass, bulb)

    await call(hass, "light.turn_on", rgb_color=(255, 0, 0), brightness=200)
    await clock.passes(0.3)  # in which it has not even come on
    await call(hass, "light.turn_on", rgb_color=(0, 0, 255), brightness=100)
    await clock.passes(10)

    assert looks(bulb) == [
        {},
        {"xy_color": xy(0, 0, 255), "transition": 0},
        {"brightness": 100, "transition": 0.75},
    ]


async def test_another_brightness_does_not_wait_until_the_colour_is_there(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    bulb = Kajplats("a", clock)
    await lit(hass, clock, bulb)

    await call(hass, "light.turn_on", color_temp_kelvin=WARM, transition=8)
    await clock.passes(2)
    await call(hass, "light.turn_on", brightness=38)
    await clock.passes(20)

    # The bulb fades only one thing at a time, so its colour stands still from then on. It is told
    # once more, and for as long as it has left.
    first, dimmed, again = looks(bulb)
    assert first == {"color_temp_kelvin": WARM, "transition": 8}
    assert dimmed == {"brightness": 38, "transition": 0.75}
    assert bulb.calls[1].at - bulb.calls[0].at == pytest.approx(2, abs=0.11)
    assert (again["color_temp_kelvin"], again["transition"]) == (WARM, pytest.approx(5.2, abs=0.2))
    assert bulb.seen == point(WARM)


async def test_what_somebody_sets_does_not_wait_for_what_has_to_be_told_again(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    bulb = Kajplats("a", clock)
    await lit(hass, clock, bulb)
    await call(hass, "light.turn_on", brightness=100, transition=9)
    await clock.passes(1)
    await call(hass, "light.turn_on", color_temp_kelvin=WARM, transition=7)
    await clock.passes(1)  # the brightness waits until that is over

    await call(hass, "light.turn_on", brightness=38)
    await clock.passes(0.2)
    assert bulb.last == {"brightness": 38, "transition": 0.75}

    await clock.passes(20)
    assert [sorted({*data} - {"transition"}) for data in looks(bulb)] == [
        ["brightness"],
        ["color_temp_kelvin"],
        ["brightness"],
        ["color_temp_kelvin"],
    ]
    assert (bulb.seen, bulb.brightness) == (point(WARM), 38)


async def test_a_long_fade_of_both_never_has_two_fades_in_one_command(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    bulb = Kajplats("a", clock)
    await lit(hass, clock, bulb)

    change = {"color_temp_kelvin": WARM, "brightness": 38, "transition": 20}
    await call(hass, "light.turn_on", **change)
    await clock.passes(30)
    so_far = len(bulb.calls)

    # No bulb can do that in one go, so it is told where to be in between.
    assert so_far > 40
    assert not [data for data in looks(bulb) if len(data) == 3 and data["transition"]]
    assert (bulb.seen, bulb.brightness) == (point(WARM), 38)
    await clock.passes(600)
    assert len(bulb.calls) == so_far


# --- a bulb that has only answered ----------------------------------------------------------------


@both_modes
@pytest.mark.parametrize("before", ["Solid", *EFFECTS])
@pytest.mark.parametrize("what", ["color", "brightness"])
async def test_a_bulb_that_shows_something_else_is_told_again(
    hass: HomeAssistant,
    clock: FakeTime,
    bulbs: list[Kajplats],
    mode: str,
    before: str,
    what: str,
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", 7.6, effect=before, rgb_color=(0, 0, 255))
    forget(bulbs)

    bulbs[2].misses = [what]
    await tell(hass, clock, "light.turn_on", 5, color_temp_kelvin=WARM, brightness=38)

    assert seen(bulbs) == {point(WARM)}
    assert {bulb.brightness for bulb in bulbs} == {38}
    # It is told only what it has missed, and nobody else is told anything.
    for bulb in bulbs:
        parts = ["brightness" if "brightness" in data else "color" for data in looks(bulb) if data]
        assert parts == ["color", "brightness", *([what] if bulb is bulbs[2] else [])]
    so_far = [len(bulb.calls) for bulb in bulbs]
    await clock.passes(600)
    assert [len(bulb.calls) for bulb in bulbs] == so_far


@both_modes
async def test_a_bulb_that_goes_off_right_after_it_was_told_something_is_switched_on_again(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], mode: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", 0.6, color_temp_kelvin=WARM, brightness=38)
    forget(bulbs)

    bulbs[3].changes_by_itself(is_on=False)
    await clock.passes(5)

    assert looks(bulbs[3]) == [
        {},
        {"color_temp_kelvin": WARM, "transition": 0},
        {"brightness": 38, "transition": 0.75},
    ]
    assert seen(bulbs) == {point(WARM)}


async def test_a_bulb_that_never_shows_it_is_given_up_on_and_reported(
    hass: HomeAssistant,
    clock: FakeTime,
    bulbs: list[Kajplats],
    caplog: pytest.LogCaptureFixture,
) -> None:
    await lit(hass, clock, *bulbs)
    bulbs[1].misses = ["color"] * 100

    await tell(hass, clock, "light.turn_on", 600, color_temp_kelvin=WARM)

    white = {"color_temp_kelvin": WARM, "transition": 0}
    first, *others = looks(bulbs[1])
    assert first == {**white, "transition": 0.75}
    assert others == [white] * 5
    assert pauses(bulbs[1], "turn_on", white) == [2, 4, 8, 16]
    ours = [one for one in caplog.records if one.name == "custom_components.fauxled.fixture"]
    (warning,) = [one.message for one in ours if one.levelno >= logging.WARNING]
    assert "light.gu10_575lm_3" in warning

    # That is about this white. The next look gets another chance.
    bulbs[1].misses.clear()
    await tell(hass, clock, "light.turn_on", 5, color_temp_kelvin=3000)
    assert seen(bulbs) == {point(3000)}


@both_modes
@pytest.mark.parametrize(
    "own", [{"xy_color": (0.15, 0.06)}, {"brightness": 200}, {"service": "turn_off"}]
)
async def test_what_somebody_sets_right_after_the_strip_is_no_mistake_of_the_bulb(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], mode: str, own: dict[str, Any]
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", 5, color_temp_kelvin=6000, brightness=38)
    await tell(hass, clock, "light.turn_on", 1, color_temp_kelvin=WARM)

    await by_hand(hass, clock, bulbs[0], **own)
    so_far = len(bulbs[0].calls)
    await clock.passes(60)

    assert len(bulbs[0].calls) == so_far
    assert bulbs[0].is_on == ("service" not in own)
    for name in own.keys() - {"service"}:
        assert getattr(bulbs[0], name) == own[name]


async def test_the_diagnostics_say_how_often_a_bulb_had_to_be_told_again(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], hass_client: Any
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    bulbs[2].misses = ["color", "color", "brightness"]
    await lit(hass, clock, *bulbs, color_temp_kelvin=WARM)
    await clock.passes(30)

    entry = hass.config_entries.async_get_entry("shelf")
    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert seen(bulbs) == {point(WARM)}
    corrected = [light["corrected"] for light in report["lights"]]
    assert (corrected[2] > 1, corrected[:2] + corrected[3:]) == (True, [0] * 4)


async def test_a_bulb_that_has_shown_it_may_change_by_itself_later(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    await lit(hass, clock, *bulbs)

    # Somebody has a remote that talks to the bulb and not to Home Assistant.
    bulbs[0].changes_by_itself(brightness=9)
    await clock.passes(600)

    assert looks(bulbs[0]) == []


@both_modes
async def test_a_light_that_never_says_anything_is_taken_at_its_word(
    hass: HomeAssistant, clock: FakeTime, mode: str
) -> None:
    light = Silent("a", clock)
    await add_strip(hass, light, delivery_mode=mode)
    await call(hass, "light.turn_on", rgb_color=(255, 0, 0))
    await clock.passes(600)

    # It could have missed all of that. So it is told a second time, and then never again.
    ons = [{}] if mode == "send_only" else [{}, {}]
    look = [{"rgb_color": (255, 0, 0), "transition": 0}, {"brightness": 255, "transition": 0.75}]
    assert looks(light) == [*ons, *look] * 2

    await call(hass, "light.turn_on", rgb_color=(0, 0, 255))
    await clock.passes(600)
    assert looks(light, 2 * len([*ons, *look])) == [{"rgb_color": (0, 0, 255), "transition": 0.75}]
    so_far = len(light.calls)

    await call(hass, "light.turn_off")
    await clock.passes(600)
    assert told(light, so_far) == [("turn_off", {"transition": 0.75})]


async def test_in_an_effect_with_long_ticks_a_bulb_does_not_keep_an_old_colour_either(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    await add_strip(hass, *bulbs)
    await tell(hass, clock, "light.turn_on", 0.5, effect="Runner Wave")
    await control(hass, INTENSITY, 255)
    await control(hass, PACE, 20)
    await clock.passes(100)
    old = seen(bulbs)
    bulbs[0].misses = ["color"]

    await clock.passes(20)

    # Without that, it would have another colour than the effect wants for 20 seconds.
    (first, second) = bulbs[0].calls[-2:]
    assert second.data["xy_color"] == first.data["xy_color"]
    assert second.at - first.at < 3
    assert bulbs[0].seen in {*old, first.data["xy_color"]}


# --- an off is the last word ----------------------------------------------------------------------


async def comes_on(hass: HomeAssistant) -> None:
    await call(hass, "light.turn_on", color_temp_kelvin=WARM, brightness=38)


async def fades_over(hass: HomeAssistant) -> None:
    await call(hass, "light.turn_on", color_temp_kelvin=6000, brightness=200, transition=0)
    await call(hass, "light.turn_on", color_temp_kelvin=WARM, brightness=38, transition=3)


async def fades_for_long(hass: HomeAssistant) -> None:
    await call(hass, "light.turn_on", color_temp_kelvin=6000, brightness=200, transition=0)
    await call(hass, "light.turn_on", color_temp_kelvin=WARM, brightness=38, transition=60)


async def plays(hass: HomeAssistant) -> None:
    await call(hass, "light.turn_on", effect="Aurora (native)")


@both_modes
@pytest.mark.parametrize("since", [0.05, 0.1, 0.2, 0.35, 0.6, 1.2, 1.9, 3.3])
@pytest.mark.parametrize(
    ("happens", "misses"),
    [
        (comes_on, []),
        (fades_over, []),
        (fades_for_long, []),
        (plays, []),
        (comes_on, ["color"] * 2),
    ],
    ids=["comes_on", "fades_over", "fades_for_long", "plays", "misses_a_colour"],
)
async def test_nothing_comes_after_an_off_and_nothing_is_under_way(
    hass: HomeAssistant,
    clock: FakeTime,
    bulbs: list[Kajplats],
    mode: str,
    since: float,
    happens: Callable[[HomeAssistant], Awaitable[None]],
    misses: list[str],
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    for bulb in bulbs:
        bulb.misses = [*misses]
    await happens(hass)
    await clock.passes(since)

    await tell(hass, clock, "light.turn_off", 60)

    for bulb in bulbs:
        assert [one.service for one in bulb.calls].count("turn_off") == 1
        assert bulb.calls[-1].service == "turn_off"
        assert bulb.mistakes == []  # such as an off in the middle of a fade
    assert seen(bulbs) == {None}


async def test_a_fade_ends_where_it_is_before_a_bulb_is_switched_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    bulb = Kajplats("a", clock)
    await lit(hass, clock, bulb, color_temp_kelvin=5000, brightness=100)
    await call(hass, "light.turn_on", brightness=200, transition=4)
    await clock.passes(2)

    await tell(hass, clock, "light.turn_off", 5)

    # Nobody sees it jump, neither to the end of the fade nor back.
    _, (service, still), off = told(bulb)
    assert (service, still["transition"]) == ("turn_on", 0)
    assert still["brightness"] == pytest.approx(150, abs=5)
    assert still.keys() == {"brightness", "transition"}
    assert off == ("turn_off", {"transition": 0.75})


@both_modes
@pytest.mark.parametrize("after", [0.6, 60, 3600])
async def test_a_bulb_that_comes_on_by_itself_is_switched_off_again(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], mode: str, after: float
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on", effect="Runner Wave")
    await tell(hass, clock, "light.turn_off", after)
    forget(bulbs)

    bulbs[4].changes_by_itself(is_on=True)
    await clock.passes(2)

    assert told(bulbs[4]) == [("turn_off", {})]
    assert [told(bulb) for bulb in bulbs[:4]] == [[]] * 4
    assert seen(bulbs) == {None}


@both_modes
async def test_a_bulb_that_stays_on_is_told_until_it_says_that_it_is_off(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], mode: str
) -> None:
    await add_strip(hass, *bulbs, delivery_mode=mode)
    await tell(hass, clock, "light.turn_on")
    forget(bulbs)

    bulbs[0].misses = ["turn_off"] * 8  # it answers all of these
    await tell(hass, clock, "light.turn_off", 180)

    assert told(bulbs[0]) == [("turn_off", {"transition": 0.75}), *[("turn_off", {})] * 8]
    assert pauses(bulbs[0], "turn_off", {}) == [2, 4, 8, 16, 30, 30, 30]
    assert [len(bulb.calls) for bulb in bulbs[1:]] == [1] * 4
    assert seen(bulbs) == {None}


async def test_a_bulb_that_was_without_power_does_not_stay_on_if_the_strip_is_off(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    await add_strip(hass, *bulbs)
    await tell(hass, clock, "light.turn_on")
    await tell(hass, clock, "light.turn_off")
    bulbs[0].goes(available=False)
    await clock.passes(60)

    bulbs[0].gets_power()
    bulbs[0].goes(available=True)
    await clock.passes(2)

    assert told(bulbs[0])[-1] == ("turn_off", {})
    assert seen(bulbs) == {None}


@pytest.mark.parametrize("service", ["light.turn_on", "light.toggle", "homeassistant.turn_on"])
async def test_a_bulb_that_somebody_switches_on_stays_on(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats], service: str
) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    await add_strip(hass, *bulbs)
    await tell(hass, clock, "light.turn_on")
    await tell(hass, clock, "light.turn_off", 0.5)
    forget(bulbs)

    data = {"entity_id": bulbs[0].entity_id}
    switching = hass.async_create_task(hass.services.async_call(*service.split("."), data, True))
    await clock.passes(600)
    await switching
    bulbs[0].changes_by_itself(brightness=9)  # and dims it with a remote
    await clock.passes(600)

    assert told(bulbs[0]) == [("turn_on", {})]
    assert bulbs[0].is_on

    # From the next time that the strip is switched off, it is a bulb like all others again.
    await tell(hass, clock, "light.turn_on")
    await tell(hass, clock, "light.turn_off")
    bulbs[0].changes_by_itself(is_on=True)
    await clock.passes(2)
    assert seen(bulbs) == {None}


async def test_a_bulb_that_comes_on_with_its_room_stays_on_too(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    await lit(hass, clock, *bulbs)
    kitchen = area_registry.async_get(hass).async_create("Kitchen").id
    entity_registry.async_get(hass).async_update_entity(bulbs[1].entity_id, area_id=kitchen)
    await tell(hass, clock, "light.turn_off")
    forget(bulbs)

    # Such an action does not name the bulb.
    data = {"area_id": kitchen}
    switching = hass.async_create_task(hass.services.async_call("light", "turn_on", data, True))
    await clock.passes(60)
    await switching

    assert [bulb.is_on for bulb in bulbs] == [False, True, False, False, False]
    assert told(bulbs[1]) == [("turn_on", {})]  # which is what the action has told it


async def test_a_strip_that_was_never_switched_off_leaves_its_bulbs_alone(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    bulbs[1]._attr_is_on = True
    await add_strip(hass, *bulbs)

    bulbs[0].changes_by_itself(is_on=True)
    await clock.passes(600)

    assert not any(bulb.calls for bulb in bulbs)


async def test_a_strip_that_is_on_again_switches_nothing_off(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    await add_strip(hass, *bulbs)
    await tell(hass, clock, "light.turn_on")
    bulbs[0].misses = ["turn_off"] * 3
    await tell(hass, clock, "light.turn_off", 2)
    assert len(told(bulbs[0])) == 5  # three for on, and two of these

    await tell(hass, clock, "light.turn_on", 60, color_temp_kelvin=WARM, brightness=38)

    assert [bulb.calls[-1].service for bulb in bulbs] == ["turn_on"] * 5
    assert seen(bulbs) == {point(WARM)}


async def test_a_bulb_that_is_gone_and_a_bulb_that_refuses_are_told_off_plainly(
    hass: HomeAssistant, clock: FakeTime, bulbs: list[Kajplats]
) -> None:
    await add_strip(hass, *bulbs)
    await tell(hass, clock, "light.turn_on")
    forget(bulbs)
    gone, refuses, *_ = bulbs
    gone.goes(available=False)
    refuses.error = HomeAssistantError("Channel is closed")

    await tell(hass, clock, "light.turn_off", 8, transition=3)
    refuses.error = None
    gone.goes(available=True)
    await clock.passes(35)

    assert told(gone) == [("turn_off", {})]
    first, *others = told(refuses)
    assert first == ("turn_off", {"transition": 3})
    assert others == [("turn_off", {})] * len(others)
    assert seen(bulbs) == {None}
