"""Native effects on the lights of a strip: fades instead of frames (ADR 0013 to 0015)."""

import asyncio
from datetime import timedelta
from itertools import pairwise
from typing import Any

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.fauxled.fixture import CALL_TIMEOUT
from custom_components.fauxled.runtime import Runtime
from fakes import Call, FakeLight, FakeTime, add_strip, call, control, settle
from fauxled.engine import Strip
from fauxled.native import DIRECTIONS
from harness import (
    async_fire_time_changed,
    get_diagnostics_for_config_entry,
    mock_restore_cache_with_extra_data,
)

PACE, DIRECTION = "number.shelf_seconds_per_spot", "select.shelf_direction"
RATE, MODE = "number.shelf_frame_rate", "select.shelf_delivery_mode"
TICKS, ON_TIME = "sensor.shelf_tick_rate", "sensor.shelf_fades_on_time"
JOIN = round(0.75 + 0.2, 1)  # the transition with which a light comes to the path


def lights_of(clock: FakeTime, count: int = 5, latency: float = 0.3) -> list[FakeLight]:
    return [FakeLight(f"l{i}", clock, latency=latency) for i in range(count)]


async def start(
    hass: HomeAssistant, lights: list[FakeLight], effect: str = "Duet", **options: Any
) -> Runtime:
    """Set up a strip and start an effect at 0 on the clock.

    In Duet, all lights have a knot every four seconds, in red and in blue by turns.
    """
    entry = await add_strip(hass, *lights, **options)
    runtime: Runtime = entry.runtime_data
    if effect == "Duet":
        await call(hass, "fauxled.set_colors", color1=[255, 0, 0], color2=[0, 0, 255])
    await call(hass, "light.turn_on", effect=effect)
    clock = lights[0].time
    assert clock is not None
    clock.begin = clock.now  # type: ignore[attr-defined]
    await settle()
    return runtime


def told(light: FakeLight, begin: float = 0) -> list[Call]:
    """Return what a light was told since a moment, counted from the start of the effect."""
    zero: float = light.time.begin  # type: ignore[union-attr]
    return [call for call in light.calls if call.at - zero >= begin - 1e-6]


def times(light: FakeLight, begin: float = 0) -> list[float]:
    zero: float = light.time.begin  # type: ignore[union-attr]
    return [round(call.at - zero, 3) for call in told(light, begin)]


def transitions(light: FakeLight, begin: float = 0) -> list[float]:
    return [call.data["transition"] for call in told(light, begin)]


def knots(runtime: Runtime, lamp: int, until: float) -> list[float]:
    """Return when a knot reaches a lamp, in seconds, if nothing is changed until then."""
    assert runtime.plan is not None
    course = runtime.plan.course
    found = [course.edge(lamp, 0.0).end]
    while (end := course.edge(lamp, found[-1]).end) * course.seconds_per_spot < until:
        found.append(end)
    return [round(phase * course.seconds_per_spot, 3) for phase in found]


def state(hass: HomeAssistant, entity_id: str) -> str:
    found = hass.states.get(entity_id)
    assert found is not None
    return found.state


def attribute(hass: HomeAssistant, name: str, entity_id: str = "light.shelf") -> Any:
    found = hass.states.get(entity_id)
    assert found is not None
    return found.attributes.get(name)


async def sensors_update(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await settle()


async def stop(hass: HomeAssistant, clock: FakeTime) -> None:
    switching = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(30)
    await switching


# --- fades instead of frames ----------------------------------------------------------------------


async def test_every_light_gets_a_fade_for_every_knot(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock)
    await start(hass, lights)

    await clock.passes(30)

    for light in lights:
        # First they come to the path. Then they have what is left of the first edge, and from the
        # first knot on it is a fade of four seconds each, a little longer than the way to go.
        assert times(light) == [0, 0.75, 4, 8, 12, 16, 20, 24, 28]
        assert transitions(light) == [JOIN, 3.5, *[4.2] * 7]
    # The colour of a light is the next one of the light behind it.
    shown = [[call.data["rgb_color"] for call in told(light, 4)] for light in lights]
    for before, after in pairwise(shown):
        assert after[1:] == before[:-1]
    await stop(hass, clock)


async def test_in_runner_the_lights_are_told_where_the_palette_has_its_colours(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights, "Runner")

    await clock.passes(38)

    assert runtime.plan is not None
    course = runtime.plan.course
    for number, light in enumerate(lights):
        # What the core says of this strip is what the lights are told, each at its own knots.
        assert times(light, 4) == [at for at in knots(runtime, number, 38) if at >= 4]
        targets = [course.edge(number, at / 4 + 1e-3).target for at in times(light, 4)]
        # How dark a colour is goes into the brightness, and the light is told its full value.
        assert [call_.data["rgb_color"] for call_ in told(light, 4)] == [
            tuple(round(channel * 255 / max(target)) for channel in target) for target in targets
        ]
    # A light does what the one before it did a spot earlier.
    first, second = ({*times(light, 9)} for light in lights[:2])
    assert {at for at in second if at > 13} == {at + 4 for at in first if at <= 34}
    await stop(hass, clock)


async def test_in_handover_only_two_lights_are_told_something(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Handover")
    await call(hass, "fauxled.set_palette", palette="Rainbow")

    await clock.passes(39)

    for number, light in enumerate(lights):
        # At 4 * k, the light is at lamp k. It has come up for that since one spot, and goes down.
        assert times(light, 4) == [
            at for at in range(4, 40, 4) if at // 4 % 5 in ((number - 1) % 5, number)
        ]
        for call_ in told(light, 4):
            up = call_.data["brightness"] > 1
            # It comes up in the colour of this pass, and goes down in it: that needs no colour.
            assert ("rgb_color" in call_.data) == up
            assert call_.data["transition"] == 4.2
    await stop(hass, clock)


async def test_spread_tells_every_light_once_and_then_nothing_happens(
    hass: HomeAssistant, clock: FakeTime, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[float] = []
    plan = Strip.plan
    monkeypatch.setattr(
        Strip,
        "plan",
        lambda self, *args, **more: (asked.append(clock.now), plan(self, *args, **more))[1],
    )
    lights = lights_of(clock)
    await start(hass, lights, "Spread")

    await clock.passes(3600)

    assert [times(light) for light in lights] == [[0]] * 5
    assert {light.last["transition"] for light in lights} == {JOIN}
    assert len({light.last["rgb_color"] for light in lights}) == 5
    assert max(asked) < clock.begin + 1  # type: ignore[attr-defined]
    await stop(hass, clock)


@pytest.mark.parametrize("count", [1, 2, 10, 50])
async def test_strips_of_any_length_keep_to_the_budget(
    hass: HomeAssistant, clock: FakeTime, count: int
) -> None:
    lights = lights_of(clock, count)
    await start(hass, lights, "Runner")
    await control(hass, PACE, 0.5)
    await clock.passes(30)

    first = 10
    commands = sum(len(told(light, first)) for light in lights)

    assert 0 < commands / 20 <= 5 * 1.1
    assert max(light.most_busy for light in lights) == 1
    # A fade is one and a half times as long as they need, but at least half a second.
    assert min(min(transitions(light, first)) for light in lights) >= 0.5 + 0.2
    await stop(hass, clock)


# --- lights that are late, fail, or come and go ---------------------------------------------------


async def test_a_light_that_stalls_skips_a_knot_and_rejoins_when_it_answers(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights, "Runner")
    await clock.passes(7)
    ahead = knots(runtime, 2, 40)
    lights[2].latency = 8.0  # from its next command on
    await clock.passes(4)
    lights[2].latency = 0.3
    await clock.passes(24)

    stalled = next(at for at in ahead if at > 7)
    answer = stalled + 8
    skipped = [at for at in ahead if stalled < at < answer]
    # From its answer on, it goes to the next knot with the others, and has the colours that it
    # would have had without the stall.
    later = [at for at in ahead if answer < at < 35]
    assert times(lights[2], 7) == pytest.approx([stalled, answer, *later], abs=0.002)
    assert told(lights[2], answer)[0].data["transition"] == round(later[0] - answer + 0.2, 1)
    assert lights[2].most_busy == 1
    for number in (0, 1, 3, 4):
        assert times(lights[number], 7) == [at for at in knots(runtime, number, 35) if at > 7]
    assert len(skipped) == 2
    assert [fixture.late_fades for fixture in runtime.fixtures] == [0, 0, 1, 0, 0]
    # Its fade had brought it to the first of them, so it has missed the other one.
    assert [fixture.knots_skipped for fixture in runtime.fixtures] == [0, 0, 1, 0, 0]
    await stop(hass, clock)


async def test_a_light_is_told_something_at_the_moment_of_its_answer(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await clock.passes(7)
    lights[2].latency = 6.0
    await clock.passes(2)
    lights[2].latency = 0.3

    await clock.passes(8)

    # 14 s: the knot of 16 s is still two seconds ahead, so there is no need to skip that one.
    assert times(lights[2], 8) == [8, 14, 16]
    assert told(lights[2], 14)[0].data["transition"] == 2.2
    await stop(hass, clock)


async def test_a_light_that_fails_is_told_again_and_counts_as_late(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    runtime = await start(hass, lights)
    await clock.passes(7)
    lights[0].error = HomeAssistantError("no route")
    await clock.passes(1.35)
    lights[0].error = None
    await clock.passes(4)

    # It fails at 8.3 s, and has to be told everything, in case it has shown something else.
    assert times(lights[0], 8) == [8, 8.3, 9.05, 12]
    assert {"rgb_color", "brightness"} <= told(lights[0], 8.3)[0].data.keys()
    assert [fixture.late_fades for fixture in runtime.fixtures] == [1, 0]
    assert times(lights[1], 8) == [8, 12]
    await stop(hass, clock)


async def test_a_light_that_keeps_failing_gets_some_rest(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    lights[0].error = HomeAssistantError("no route")
    await start(hass, lights)

    await clock.passes(60)

    gaps = [later - earlier for earlier, later in pairwise(times(lights[0]))]
    assert gaps[0] == pytest.approx(0.3)
    assert gaps[1:5] == pytest.approx([1.3, 2.3, 4.3, 8.3], abs=0.01)
    # It is told the next time 30 s after the last attempt, and then follows as if nothing had been.
    lights[0].error = None
    await clock.passes(20)
    assert times(lights[0], 60) == pytest.approx([63.1, 64, 68, 72, 76, 80], abs=0.01)
    await stop(hass, clock)


async def test_a_light_that_never_answers_is_given_up_on(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    lights[0].latency = 1000
    runtime = await start(hass, lights)

    await clock.passes(CALL_TIMEOUT - 1)
    assert times(lights[0]) == [0]
    lights[0].latency = 0.3
    await clock.passes(10)

    assert CALL_TIMEOUT == 10
    assert times(lights[0]) == pytest.approx([0, 10, 10.75, 12, 16], abs=0.01)
    assert runtime.fixtures[0].failed == 1
    assert times(lights[1]) == [0, 0.75, 4, 8, 12, 16]
    await stop(hass, clock)


async def test_a_light_that_only_reports_later_is_waited_for(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    lights[0].latency, lights[0].reports_after = 0, 0.9
    await start(hass, lights)

    await clock.passes(9)

    # It is back on the path at 0.75 s, but can only be told so at 0.9 s.
    assert times(lights[0]) == [0, 0.9, 4, 8]
    await stop(hass, clock)


async def test_a_light_that_says_nothing_at_all_still_follows(
    hass: HomeAssistant, clock: FakeTime, monkeypatch: pytest.MonkeyPatch
) -> None:
    lights = lights_of(clock, 2, latency=0)
    monkeypatch.setattr(lights[0], "_report", lambda *_: None)
    await start(hass, lights)

    await clock.passes(9)

    # Nobody waits for its answer for longer than a second.
    assert times(lights[0]) == pytest.approx([0, 1, 4, 8], abs=0.01)
    await stop(hass, clock)


async def test_a_light_that_comes_back_joins_in_at_once(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(5)
    lights[1].goes(available=False)
    await clock.passes(4.5)
    assert times(lights[1], 5) == []

    lights[1].goes(available=True)
    await clock.passes(3)

    # At 9.5 s, the next knot is due in 2.5 s. It first comes to the path, like at the beginning.
    assert times(lights[1], 5) == [9.5, 10.25, 12]
    assert told(lights[1], 9.5)[0].data["transition"] == JOIN
    assert times(lights[0], 5) == [8, 12]
    assert runtime.fixtures[1].late_fades == 0  # nobody can be late who was not there
    await stop(hass, clock)


async def test_a_light_that_cannot_fade_jumps_from_knot_to_knot(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 3)
    lights[1] = FakeLight("l1", clock, fades=False)
    await start(hass, lights)

    await clock.passes(13)

    assert "transition" not in lights[1].last
    assert times(lights[1]) == [0, 4, 8, 12]
    # It has the colour of the knot that the others have just reached, not of the one to come.
    reached = told(lights[0], 0.75)[0].data["rgb_color"]
    assert told(lights[1], 8)[0].data["rgb_color"] == reached
    await stop(hass, clock)


# --- changes --------------------------------------------------------------------------------------


async def test_another_pace_takes_effect_at_once_and_moves_nothing(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(9)
    before = [light.last["rgb_color"] for light in lights]
    phase = runtime.look["native"]["phase"]

    await control(hass, PACE, 2)
    await clock.passes(8)

    # A quarter of the way from the knot at 8 s is done, so three quarters of two seconds are left.
    assert runtime.look["native"]["phase"] > phase
    for light, color in zip(lights, before, strict=True):
        assert times(light, 9) == [9, 10.5, 12.5, 14.5, 16.5]
        assert transitions(light, 9) == [1.7, 2.2, 2.2, 2.2, 2.2]
        assert told(light, 9)[0].data["rgb_color"] == color  # it still is on its way there
    assert (state(hass, PACE), attribute(hass, "seconds_per_spot")) == ("2.0", 2)
    await stop(hass, clock)


async def test_the_master_speed_changes_the_pace_too(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 2)
    await start(hass, lights)
    await clock.passes(9)

    await call(hass, "fauxled.set_speed", master_speed=2)
    await clock.passes(4)

    assert times(lights[0], 9) == [9, 10.5, 12.5]
    await sensors_update(hass)
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 2
    assert attribute(hass, "seconds_per_spot") == 4  # what the user has asked for
    await stop(hass, clock)


async def test_a_light_that_is_busy_hears_of_a_change_when_it_answers(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    lights[1].latency = 1.5
    await start(hass, lights)
    await clock.passes(8.5)

    await call(hass, "fauxled.set_palette", palette="Lava")
    await clock.passes(2)

    assert times(lights[0], 8) == [8, 8.5]
    assert times(lights[1], 8) == [8, 9.5]
    assert transitions(lights[1], 9.5) == [2.7]
    await stop(hass, clock)


@pytest.mark.parametrize(
    ("direction", "lit"),
    [
        ("forward", "2 3 4 0 1 2 3 4 0"),
        ("backward", "2 1 0 4 3 2 1 0 4"),
        # Two lights that are as far from the middle as each other do the same.
        ("center_out", "04 - 2 13 04 - 2 13 04"),
        ("edges_in", "2 - 04 13 2 - 04 13 2"),
        ("back_and_forth", "2 3 4 3 2 1 0 1 2"),
    ],
)
async def test_every_direction_can_be_chosen(
    hass: HomeAssistant, clock: FakeTime, direction: str, lit: str
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Handover")
    assert (state(hass, DIRECTION), attribute(hass, "options", DIRECTION)) == (
        "forward",
        [*DIRECTIONS],
    )

    await control(hass, DIRECTION, direction)
    await clock.passes(39)

    assert (state(hass, DIRECTION), attribute(hass, "direction")) == (direction, direction)
    # Which lights begin to come up at 4 s, at 8 s and so on, each a spot before it is their turn.
    rising = {
        (at, number)
        for number, light in enumerate(lights)
        for at, call_ in zip(times(light), told(light), strict=True)
        if call_.data.get("brightness", 0) > 1
    }
    assert [
        "".join(str(number) for number in range(5) if (at, number) in rising) or "-"
        for at in range(4, 40, 4)
    ] == lit.split()
    await stop(hass, clock)


async def test_the_brightness_of_the_strip_does_not_wait_for_a_knot(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Spread")
    await clock.passes(100)

    await call(hass, "light.turn_on", brightness=51)
    await clock.passes(10)

    for light in lights:
        assert times(light, 100) == [100]
        # The colour stays, and only the brightness changes, over WLED's usual transition.
        assert told(light, 100)[0].data.keys() == {"brightness", "transition"}
        assert transitions(light, 100) == [JOIN]
    assert max(light.last["brightness"] for light in lights) == 51
    await stop(hass, clock)


async def test_whoever_changes_the_level_is_heard_at_once(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights, "Spread")
    await clock.passes(100)

    runtime.async_turn_on(51)
    await clock.passes(1)

    assert [times(light, 100) for light in lights] == [[100]] * 5
    await stop(hass, clock)


async def test_a_moving_effect_goes_on_at_another_brightness(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    await start(hass, lights)
    await clock.passes(9)

    await call(hass, "light.turn_on", brightness=51, transition=1.5)
    await clock.passes(4)

    light = lights[0]
    assert times(light, 9) == [9, 10.5, 12]
    assert transitions(light, 9) == [1.7, 1.7, 4.2]
    # It is there after the 1.5 s, on the way to the next colour, and has it from then on.
    assert told(light, 9)[0].data["brightness"] < 51
    assert told(light, 9)[1].data["brightness"] == 51
    await stop(hass, clock)


async def test_a_strip_that_is_switched_on_with_a_transition_comes_up_in_one_fade(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Spread")
    await stop(hass, clock)
    clock.begin = clock.now  # type: ignore[attr-defined]

    await call(hass, "light.turn_on", brightness=200, transition=5)
    await clock.passes(20)

    for light in lights:
        assert (times(light), transitions(light)) == ([0], [5.2])
    assert max(light.last["brightness"] for light in lights) == 200
    await stop(hass, clock)


async def test_a_strip_that_was_off_goes_on_where_it_stopped(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(9)
    await stop(hass, clock)
    assert all(light.calls[-1].service == "turn_off" for light in lights)
    phase = runtime.look["native"]["phase"]
    clock.begin = clock.now  # type: ignore[attr-defined]
    await clock.passes(1000)

    await call(hass, "light.turn_on")
    await clock.passes(3.5)

    assert phase == pytest.approx(9 / 4, abs=0.26)
    assert runtime.look["native"]["phase"] == pytest.approx(phase, abs=1)
    for light in lights:
        # Everything is told again, because the lights were off.
        assert {"rgb_color", "brightness"} <= told(light, 1000)[0].data.keys()
    await stop(hass, clock)


async def test_switching_off_does_not_wait_for_a_fade(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await clock.passes(9)

    switching = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(1)

    assert switching.done()
    assert [light.calls[-1].service for light in lights] == ["turn_off"] * 5
    assert {light.calls[-1].at for light in lights} == {clock.begin + 9}  # type: ignore[attr-defined]


# --- both families --------------------------------------------------------------------------------


async def test_a_strip_goes_from_frames_to_fades_and_back(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2, latency=0.05)
    await start(hass, lights, "L-Rainbow")
    await clock.passes(3)
    assert state(hass, TICKS) != "unavailable"

    await call(hass, "light.turn_on", effect="Duet")
    await clock.passes(7.05)

    # The next tick finds the native effect, and from then on there are none. The light is on the
    # path 0.75 s after the change, and at the first knot four seconds after it.
    assert times(lights[0], 3.05) == [3.1, 3.75, 7]
    assert transitions(lights[0], 3.05) == [0.8, 3.5, 4.2]

    await call(hass, "light.turn_on", effect="L-Rainbow")
    await clock.passes(3)

    # Frames again, at once, and all of the light is told: nobody knows how far its fade has come.
    frames = told(lights[0], 10.05)
    assert len(frames) == pytest.approx(30, abs=2)
    assert frames[0].at - clock.begin == pytest.approx(10.05, abs=0.01)  # type: ignore[attr-defined]
    assert {"rgb_color", "brightness"} <= frames[0].data.keys()
    assert {call_.data["transition"] for call_ in frames} == {0.1}
    await stop(hass, clock)


async def test_a_light_that_has_the_colour_already_is_told_it_again(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, latency=0.05)
    await start(hass, lights, "Handover")
    await call(hass, "fauxled.set_colors", color1=[255, 0, 0])
    await clock.passes(9.95)
    assert all(light.last["brightness"] in (1, 255) for light in lights)

    await call(hass, "light.turn_on", effect="Solid")
    await clock.passes(0.3)

    # In both effects, all lights are red. But some are on their way to another brightness, and what
    # becomes of that if a light only hears of one of the two is up to the light.
    for light in lights:
        assert {"rgb_color", "brightness"} <= told(light, 9.95)[0].data.keys()
        assert light.last["brightness"] > 1
    await stop(hass, clock)


async def test_a_playlist_goes_from_one_family_to_the_other(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 3, latency=0.05)
    await start(hass, lights, "Solid")
    entries = [
        {"effect": "Handover", "duration": 6, "seconds_per_spot": 2, "direction": "backward"},
        {"effect": "L-Rainbow", "duration": 3},
    ]

    await call(hass, "fauxled.start_playlist", entries=entries)
    await clock.passes(5.9)
    assert (attribute(hass, "effect"), attribute(hass, "playlist_entry")) == ("Handover", 1)
    assert attribute(hass, "seconds_per_spot") == 2
    assert attribute(hass, "playlist") == [
        {"effect": "Handover", "duration": 6, "seconds_per_spot": 2, "direction": "backward"},
        {"effect": "L-Rainbow", "duration": 3},
    ]
    assert state(hass, RATE) == "unavailable"
    before = len(lights[0].calls)

    await clock.passes(2)
    assert (attribute(hass, "effect"), attribute(hass, "playlist_entry")) == ("L-Rainbow", 2)
    assert attribute(hass, "direction") == "forward"  # an entry says all that is not usual
    assert state(hass, RATE) == "10"
    assert len(lights[0].calls) - before == pytest.approx(19, abs=2)

    await clock.passes(3)
    assert (attribute(hass, "effect"), attribute(hass, "playlist_entry")) == ("Handover", 1)
    # Its first command is a fade already, and not one more frame.
    begin = next(at for at in times(lights[0], 6.2) if transitions(lights[0], at)[0] != 0.1)
    assert begin == pytest.approx(9.1, abs=0.1)
    assert transitions(lights[0], begin)[0] == JOIN
    assert {*transitions(lights[0], begin)}.isdisjoint({0.1})
    await stop(hass, clock)


async def test_from_plain_white_a_light_jumps_to_its_first_colour(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight("a", clock, modes=("color_temp", "xy"), latency=0.2)]
    await start(hass, lights, "Solid")
    await call(hass, "light.turn_on", color_temp_kelvin=3000)
    await clock.passes(3)
    assert "color_temp_kelvin" in lights[0].last

    await call(hass, "light.turn_on", effect="Runner")
    await clock.passes(2)

    first, second = told(lights[0], 3)[:2]
    assert "xy_color" in first.data
    assert first.data["transition"] == 0
    assert second.data["transition"] > 3  # and goes on from there
    await stop(hass, clock)


async def test_a_native_effect_waits_for_answers_whatever_the_user_has_chosen(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2, latency=0)
    for light in lights:
        light.reports_after = 0.4
    runtime = await start(hass, lights, "L-Rainbow", delivery_mode="send_only")
    await clock.passes(3)
    assert attribute(hass, "delivery_mode") == "send_only"

    await call(hass, "light.turn_on", effect="Runner")
    await clock.passes(12)

    assert attribute(hass, "delivery_mode") == "readback"
    assert state(hass, MODE) == "unavailable"
    assert runtime.delivery_mode == "send_only"  # which is not forgotten
    assert runtime.fixtures[0].latency == pytest.approx(0.4)
    assert attribute(hass, "delivery_mode", "sensor.shelf_highest_latency") == "readback"
    await call(hass, "light.turn_on", effect="L-Rainbow")
    await clock.passes(2)
    assert (attribute(hass, "delivery_mode"), state(hass, MODE)) == ("send_only", "send_only")
    assert runtime.fixtures[0].latency == 0
    await stop(hass, clock)


async def test_it_waits_too_if_it_was_chosen_while_the_strip_was_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2, latency=0)
    for light in lights:
        light.reports_after = 0.4
    entry = await add_strip(hass, *lights, delivery_mode="send_only")
    (fixture, _) = entry.runtime_data.fixtures

    for effect, latency in (("Runner", 0.4), ("L-Rainbow", 0), ("Spread", 0.4)):
        await call(hass, "fauxled.set_effect", effect=effect)
        assert attribute(hass, "delivery_mode") == "send_only"  # as long as nothing is on
        await call(hass, "light.turn_on")
        await clock.passes(5)
        assert fixture.latency == pytest.approx(latency)
        await stop(hass, clock)


async def test_a_mode_that_is_chosen_meanwhile_is_for_later(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2, latency=0)
    lights[0].reports_after = lights[1].reports_after = 0.4
    runtime = await start(hass, lights)

    runtime.async_set_delivery_mode("send_only")  # nobody can do that on the page of the strip
    await clock.passes(9)

    assert (runtime.delivery_mode, runtime.delivery_mode_now) == ("send_only", "readback")
    assert runtime.fixtures[0].latency == pytest.approx(0.4)
    await stop(hass, clock)
    assert attribute(hass, "delivery_mode") == "send_only"


async def test_a_light_that_cannot_show_the_colours_says_so_once(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    lights = [FakeLight("white", clock, modes=("color_temp",)), FakeLight("b", clock)]
    await start(hass, lights)

    await clock.passes(20)

    (warning,) = [line for line in caplog.messages if "cannot show all colours" in line]
    assert warning.startswith("light.white ")
    await stop(hass, clock)


async def test_what_stands_still_changes_with_the_transition_that_was_asked_for(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    await start(hass, lights, "Spread")
    await call(hass, "fauxled.set_palette", palette="* Color 1")
    await clock.passes(5)

    await call(hass, "light.turn_on", rgb_color=[0, 0, 255], transition=10)
    await clock.passes(1)

    assert [light.last["transition"] for light in lights] == [10.2, 10.2]
    await stop(hass, clock)


# --- what the user sees ---------------------------------------------------------------------------


async def test_the_pace_is_a_number_of_seconds(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, *lights_of(clock, 1))

    pace = hass.states.get(PACE)
    assert pace is not None
    names = ("min", "max", "step", "mode", "unit_of_measurement")
    assert (pace.state, *(pace.attributes[name] for name in names)) == (
        "4.0",
        0.1,
        60.0,
        0.1,
        "box",
        "s",
    )
    await control(hass, PACE, 0.5)
    assert attribute(hass, "seconds_per_spot") == 0.5


async def test_the_strip_says_which_controls_a_native_effect_has(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await start(hass, lights_of(clock, 1), "runner")

    assert attribute(hass, "effect") == "Runner"
    assert [*attribute(hass, "controls")] == ["palette", "seconds_per_spot", "direction"]
    await call(hass, "fauxled.set_effect", effect="Spread")
    assert [*attribute(hass, "controls")] == ["palette"]
    await stop(hass, clock)


async def test_a_rainbow_has_no_colour_of_its_own(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 2)
    await start(hass, lights, "Runner")
    assert attribute(hass, "color_mode") == "brightness"

    await call(hass, "fauxled.set_palette", palette="* Color Gradient")
    assert attribute(hass, "color_mode") == "rgb"
    await call(hass, "light.turn_on", effect="Handover")
    assert attribute(hass, "color_mode") == "rgb"
    await stop(hass, clock)


async def test_what_has_no_meaning_for_fades_is_not_available(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "L-Rainbow")
    for_frames, for_fades = (RATE, MODE, TICKS), (ON_TIME,)
    assert "unavailable" not in [state(hass, name) for name in for_frames]
    assert [state(hass, name) for name in for_fades] == ["unavailable"]

    await call(hass, "light.turn_on", effect="Runner")
    assert [state(hass, name) for name in for_frames] == ["unavailable"] * 3
    assert "unavailable" not in [state(hass, name) for name in for_fades]
    assert "unavailable" not in [state(hass, name) for name in (PACE, DIRECTION)]
    await control(hass, RATE, 5)  # Home Assistant leaves out what is not available

    await stop(hass, clock)  # so that it can be set for the next time
    assert [state(hass, name) for name in (RATE, MODE)] == ["10", "readback"]
    assert state(hass, ON_TIME) == "unavailable"


async def test_a_sensor_says_how_many_fades_are_on_time(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Runner")
    await clock.passes(17)
    await sensors_update(hass)

    assert state(hass, ON_TIME) == "100"
    facts = {"seconds_per_spot": 4, "spots_per_fade": 1, "knots_skipped": 0}
    shown = hass.states.get(ON_TIME)
    assert shown is not None
    assert facts.items() <= shown.attributes.items()

    lights[0].latency = 9  # so it misses a knot, and is late for the one after that
    await clock.passes(4)
    lights[0].latency = 0.3
    await clock.passes(22)
    await sensors_update(hass)

    assert state(hass, ON_TIME) == "99"  # one of about 75 was late
    assert attribute(hass, "knots_skipped", ON_TIME) == 1
    await stop(hass, clock)


async def test_the_real_pace_is_known_at_once_after_a_change(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 4

    # Nobody has to wait for the next look at the sensors, which can take 30 s.
    await control(hass, PACE, 0.5)
    await settle()
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 0.5
    await control(hass, "number.shelf_master_speed", 0.5)
    await settle()
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 1
    await call(hass, "fauxled.set_effect", effect="Spread")
    await settle()
    for name in ("seconds_per_spot", "spots_per_fade"):
        assert attribute(hass, name, ON_TIME) is None  # it stands still
    await stop(hass, clock)


async def test_slow_lights_get_longer_fades(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 2, latency=1.4)
    await start(hass, lights)
    await control(hass, PACE, 1)
    await clock.passes(60)
    await sensors_update(hass)

    # A fade has to last one and a half times as long as they need: 2.1 s, so three spots.
    assert attribute(hass, "spots_per_fade", ON_TIME) == 3
    assert set(transitions(lights[0], 40)) == {3.2}
    assert state(hass, ON_TIME) == "100"
    await stop(hass, clock)


async def test_a_strip_that_is_too_long_for_its_pace_says_how_fast_it_really_is(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Handover")
    await control(hass, PACE, 0.1)
    await clock.passes(5)
    await sensors_update(hass)

    assert attribute(hass, "seconds_per_spot") == 0.1
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 0.4
    await stop(hass, clock)


async def test_the_diagnostics_tell_how_a_native_effect_is_played(
    hass: HomeAssistant, hass_client: Any, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    lights = lights_of(clock, 5, latency=0.05)
    entry = await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect="L-Rainbow")
    await clock.passes(2.98)
    await call(hass, "light.turn_on", effect="Duet")
    await clock.passes(13)

    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert report["tick_rate"] == 0  # there are no ticks any more
    assert report["native"] == {
        "seconds_per_spot": 4,
        "spots_per_fade": 1,
        "spots_per_wave": 2,
        "fades_per_wave": 2,
        "palette_knots": 2,
        "commands_per_second": 1.25,
        "commands_per_second_measured": pytest.approx(20 / 13, abs=0.01),
        "fades_on_time": 1,
    }
    assert report["lights"][0].items() >= {"fades": 5, "late_fades": 0, "knots_skipped": 0}.items()
    assert report["strip"]["native"]["phase"] == pytest.approx(3, abs=0.26)
    await stop(hass, clock)
    assert (await get_diagnostics_for_config_entry(hass, hass_client, entry))["native"] is None


# --- the rest of the integration ------------------------------------------------------------------


async def test_a_native_effect_goes_on_after_a_restart(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    strip = Strip([f"light.l{i}" for i in range(5)])
    strip.select("FAUXLED_DUET")
    strip.let_pass(9000)
    saved = {"on": True, "brightness": 90, "strip": strip.snapshot()}
    mock_restore_cache_with_extra_data(hass, [(State("light.shelf", "on"), saved)])
    lights = lights_of(clock, latency=0)

    await add_strip(hass, *lights)
    clock.begin = clock.now  # type: ignore[attr-defined]
    await clock.passes(4)

    # A quarter of a spot was done, so the next knot is due after three seconds.
    assert times(lights[0]) == [0, 0.75, 3]
    assert attribute(hass, "effect") == "Duet"
    await stop(hass, clock)


async def test_the_self_test_plays_native_effects_too(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await clock.passes(9)
    names = ["Duet", "L-Rainbow", "Handover", "Spread"]
    data = {"entity_id": "light.shelf", "effects": names, "duration": 3}

    testing = hass.async_create_task(
        hass.services.async_call("fauxled", "self_test", data, blocking=True, return_response=True)
    )
    await clock.passes(25)

    report = (await testing)["light.shelf"]
    assert report["passed"], report
    assert report["effects"] == dict.fromkeys(names, True)
    # Afterwards the strip goes on with what it was doing.
    for light in lights:
        light.calls.clear()
    await clock.passes(9)
    assert attribute(hass, "effect") == "Duet"
    assert [len(light.calls) for light in lights] == [2] * 5
    await stop(hass, clock)


async def test_home_assistant_can_stop_while_a_native_effect_sleeps(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Spread")
    await clock.passes(60)

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await settle()

    names = [task.get_name() for task in asyncio.all_tasks()]
    assert not [name for name in names if "Shelf: animation" in name]


async def test_removing_the_strip_leaves_nothing_behind(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await clock.passes(9)

    assert await hass.config_entries.async_unload("shelf")
    calls = [len(light.calls) for light in lights]
    await clock.passes(60)

    assert [len(light.calls) for light in lights] == calls
