"""Native effects on a strip: one command for each light in each tick (ADR 0025 and 0026).

This is the way through Home Assistant, from the engine to what a light is really told.
"""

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
from fakes import FADING, Call, FakeLight, FakeTime, add_strip, call, control, keep_fading, settle
from fauxled.engine import Strip
from fauxled.native import DIRECTIONS
from fauxled.natives import NATIVES
from harness import (
    async_fire_time_changed,
    get_diagnostics_for_config_entry,
    mock_restore_cache_with_extra_data,
)

PACE, DIRECTION = "number.shelf_seconds_per_spot", "select.shelf_direction"
INTENSITY = "number.shelf_intensity"
RATE, MODE = "number.shelf_frame_rate", "select.shelf_delivery_mode"
TICKS, ON_TIME = "sensor.shelf_tick_rate", "sensor.shelf_fades_on_time"
RAINBOW = [(255, 0, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255), (255, 0, 255)]
STILL = {"effect": "Runner Wave", "palette": "* Color 1"}  # a wave of one colour, which nobody sees
NATIVE = [spec.name for spec in NATIVES.values()]
SPOTS = {"Runner Dark", "Runner Random"}  # where only one light is lit, and the others are off


def lights_of(
    clock: FakeTime, count: int = 5, latency: float = 0.3, *, on: bool = True
) -> list[FakeLight]:
    """Return lights that are on. One that is off has to come on first (ADR 0003)."""
    return [FakeLight(f"l{i}", clock, latency=latency, on=on) for i in range(count)]


async def start(
    hass: HomeAssistant,
    lights: list[FakeLight],
    effect: str = "Runner Wave",
    palette: str = "Default",
    **options: Any,
) -> Runtime:
    """Set up a strip and start an effect at 0 on the clock, with a tick at every whole second."""
    entry = await add_strip(hass, *lights, **options)
    runtime: Runtime = entry.runtime_data
    await call(hass, "fauxled.set_palette", palette=palette)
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


def colors(light: FakeLight, begin: float = 0) -> list[tuple[int, ...]]:
    return [call.data["rgb_color"] for call in told(light, begin) if "rgb_color" in call.data]


def halfway(start: tuple[int, ...], end: tuple[int, ...]) -> tuple[int, ...]:
    """Return the colour that a light has in the middle of a fade."""
    return tuple(round((one + other) / 2) for one, other in zip(start, end, strict=True))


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


# --- the contract ---------------------------------------------------------------------------------


async def test_the_recipe_of_the_live_run_is_what_the_lights_are_told(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    # On 28 December 2026, somebody sent this by hand to five KAJPLATS bulbs, which take about 0.6
    # seconds for a command. It was completely smooth.
    lights = lights_of(clock, latency=0.6)
    await start(hass, lights, palette="Rainbow")

    await clock.passes(44.5)

    for number, light in enumerate(lights):
        # A light is left alone until its first colour comes, and then hears of one in each tick.
        assert times(light) == [*range(number, 45)]
        first, *others = told(light)
        assert first.data == {"rgb_color": RAINBOW[0], "brightness": 255, "transition": 1.0}
        for tick, call_ in enumerate(others, start=1):
            # The brightness stays as it is, so it is not even mentioned.
            assert call_.data == {"rgb_color": RAINBOW[tick % 6], "transition": 1.0}
    assert sum(len(light.calls) for light in lights) == 1 + 2 + 3 + 4 + 41 * 5 == 215
    assert max(light.most_busy for light in lights) == 1
    await stop(hass, clock)


async def test_a_bulb_like_the_real_ones_gets_nothing_but_its_colour_and_the_transition(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("kajplats", clock, modes=("color_temp", "xy"), latency=0.6, on=True)
    await start(hass, [light, *lights_of(clock, 1)], palette="Rainbow")

    await clock.passes(12.5)

    assert {frozenset(call_.data) for call_ in told(light, 1)} == {
        frozenset({"xy_color", "transition"})
    }
    assert len({call_.data["xy_color"] for call_ in told(light)}) == 6
    await stop(hass, clock)


@pytest.mark.parametrize("effect", NATIVE)
@pytest.mark.parametrize("pace", [0.5, 1, 2.5])
async def test_every_effect_sends_a_light_no_more_than_one_command_in_a_tick(
    hass: HomeAssistant, clock: FakeTime, effect: str, pace: float
) -> None:
    lights = lights_of(clock, latency=0.2)
    runtime = await start(hass, lights, "Solid")
    await control(hass, PACE, pace)
    await clock.passes(3)
    await call(hass, "light.turn_on", effect=effect)

    await clock.passes(60 * pace + 0.45)

    assert runtime.plan is not None
    course = runtime.plan.course
    assert (course.tick, course.transition) == (pace, pace)
    for number, light in enumerate(lights):
        begin = 3.0
        commands = dict(zip(times(light, begin), told(light, begin), strict=True))
        for at, call_ in [*commands.items()]:
            if call_.service == "turn_off":
                # The light has begun to fade 0.2 s after the tick did, and is dark right after it.
                commands[round(at - 0.2, 3)] = commands.pop(at)
            elif not call_.data:
                # A light that lights up again has been off. So it is switched on first, and hears
                # of its colour and its brightness as soon as it has answered what was before that.
                # These two are over at the end of the tick as well.
                color, bright = (commands.pop(round(at + 0.2 * step, 3)).data for step in (1, 2))
                assert (color.keys(), color["transition"]) == ({"rgb_color", "transition"}, 0)
                left = round(pace - 0.4, 3)
                assert bright == {"brightness": 255, "transition": left if left >= 0.3 else 0}
        ticks = [round((at - begin) / pace, 3) for at in commands]
        assert ticks[0] == number  # they come in one by one
        assert all(tick == int(tick) for tick in ticks)
        # The last thing that a light hears of a short tick is not answered when the next begins.
        assert light.most_busy == (2 if effect in SPOTS and pace == 0.5 else 1)
        others = [call_.data for call_ in commands.values() if call_.data]
        bright = sum("brightness" in data for data in others)
        if effect in SPOTS:  # of five ticks, a light needs something in three
            assert len({*ticks}) == len(ticks) == pytest.approx(3 / 5 * (60 - number), abs=2)
            assert {data["transition"] for data in others} == {pace, 0}
        else:
            assert len({*ticks}) == len(ticks) == len(others) >= 0.9 * (60 - number)
            assert {data["transition"] for data in others} == {pace}
            assert bright == 1 if effect == "Runner Wave" else bright > 40
    await stop(hass, clock)


@pytest.mark.parametrize(("intensity", "seconds"), [(0, 1.0), (128, 0.6), (255, 0.3)])
async def test_the_intensity_is_how_long_the_fades_are(
    hass: HomeAssistant, clock: FakeTime, intensity: int, seconds: float
) -> None:
    lights = lights_of(clock)
    await start(hass, lights)

    await control(hass, INTENSITY, intensity)
    await clock.passes(20)

    assert attribute(hass, "intensity") == intensity
    for light in lights:
        assert {*transitions(light, 1)} == {seconds}
        assert times(light, 5) == [*range(5, 21)]  # the pace is still the same
    await sensors_update(hass)
    # A light keeps to tenths of a second.
    assert attribute(hass, "transition", ON_TIME) == pytest.approx(seconds, abs=0.051)
    await stop(hass, clock)


async def test_a_wave_of_one_colour_tells_every_light_once_and_then_nothing_happens(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, **STILL)

    await clock.passes(3600)

    assert [times(light) for light in lights] == [[0], [1], [2], [3], [4]]
    await stop(hass, clock)


# --- the pace that somebody sets (ADR 0027) -------------------------------------------------------


async def test_at_half_a_second_every_light_changes_colour_every_half_second(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    # "When set .5 i expect each light to switch color every half a second." The bulbs that this was
    # said of take about 0.6 seconds for a command, and these take even longer.
    lights = lights_of(clock, latency=0.8)
    runtime = await start(hass, lights, "Solid", palette="Rainbow")
    await control(hass, PACE, 0.5)
    await clock.passes(3)

    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(29.9)

    for number, light in enumerate(lights):
        first = 3 + number / 2
        assert times(light, 2.9) == [first + tick / 2 for tick in range(60 - number)]
        assert {*transitions(light, 2.9)} == {0.5}
        # Each of them is another colour, and they come in their order.
        assert colors(light, 2.9) == [RAINBOW[tick % 6] for tick in range(60 - number)]
        assert light.most_busy == 2  # nobody has waited for an answer
    assert (runtime.fades_on_time, sum(f.ticks_skipped for f in runtime.fixtures)) == (1.0, 0)
    await sensors_update(hass)
    assert state(hass, ON_TIME) == "100"
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 0.5
    assert attribute(hass, "commands_per_second_measured", ON_TIME) == pytest.approx(10, abs=0.5)
    assert state(hass, "sensor.shelf_highest_latency") == "800"  # it is known, and changes nothing
    await stop(hass, clock)


@pytest.mark.parametrize("latency", [0, 0.3, 0.8, 1.4])
@pytest.mark.parametrize("pace", [0.5, 0.7, 1, 1.3])
async def test_no_answer_of_a_light_changes_the_pace(
    hass: HomeAssistant, clock: FakeTime, pace: float, latency: float
) -> None:
    lights = lights_of(clock, 3, latency=latency)
    await start(hass, lights, "Solid")
    await control(hass, PACE, pace)
    await clock.passes(3)

    await call(hass, "light.turn_on", effect="Aurora (native)")
    await clock.passes(30 * pace - 0.01)

    for number, light in enumerate(lights):
        ticks = [round((at - 3) / pace, 2) for at in times(light, 2.9)]
        assert ticks == [*range(number, 30)]
        assert {*transitions(light, 2.9)} == {pace}
    await stop(hass, clock)


@pytest.mark.parametrize("count", [1, 10, 50])
async def test_the_pace_is_the_same_on_strips_of_any_length(
    hass: HomeAssistant, clock: FakeTime, count: int
) -> None:
    lights = lights_of(clock, count)
    await start(hass, lights)
    await control(hass, PACE, 0.5)
    everybody = (count + 2) * 0.5  # is there by then
    await clock.passes(everybody + 20)

    commands = sum(len(told(light, everybody)) for light in lights)

    # Two a second for each light. Whoever sets such a pace has to know what the network can carry.
    assert commands / 20 == pytest.approx(2 * count, rel=0.05)
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 0.5
    await stop(hass, clock)


async def test_a_light_that_takes_its_commands_late_keeps_their_order(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 1, latency=1.7)
    await start(hass, lights, palette="Rainbow")

    await clock.passes(12.5)

    assert colors(lights[0]) == [RAINBOW[tick % 6] for tick in range(13)]
    assert lights[0].most_busy == 2
    await stop(hass, clock)
    assert lights[0].calls[-1].service == "turn_off"
    assert not lights[0].is_on  # what was under way did not switch it on again


# --- lights that say nothing, fail, or come and go ------------------------------------------------


async def test_one_answer_that_is_late_disturbs_nobody(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(9.5)
    lights[2].latency = 7  # for its next command only
    await clock.passes(1)
    lights[2].latency = 0.3

    await clock.passes(14)

    for number in range(5):
        assert times(lights[number], 9.5) == [*range(10, 25)]
        assert {*transitions(lights[number], 9.5)} == {1.0}
    assert sum(fixture.late_fades + fixture.ticks_skipped for fixture in runtime.fixtures) == 0
    await stop(hass, clock)


async def test_a_light_that_loses_one_answer_and_mixes_up_the_others_misses_nothing(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    answers_after = iter([1.7, 30, 0.1, 1.2, 1.2])  # of its commands from 0.5 s on

    class Muddled(FakeLight):
        async def async_turn_on(self, **data: Any) -> None:
            self.latency = next(answers_after) if self.calls else 0.1
            await super().async_turn_on(**data)

    light = Muddled("l0", clock, on=True)
    runtime = await start(hass, [light])
    await control(hass, PACE, 0.5)

    await clock.passes(2.9)
    answers_after = iter([0.1] * 9)
    await clock.passes(4)

    # What counts is that it has answered one of its last commands. The lost one will never be
    # answered, and the first one is answered after the third.
    assert times(light) == [n / 2 for n in range(14)]
    assert runtime.fixtures[0].ticks_skipped == 0
    answers_after = iter([0.1] * 9)
    await stop(hass, clock)


async def test_a_light_that_answers_nothing_skips_ticks_and_rejoins_when_it_does(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(9.5)
    lights[2].latency = 6.5  # for all commands from now on, until the first of them is answered
    await clock.passes(6.9)
    lights[2].latency = 0.3

    await clock.passes(8.1)

    # It answers in the middle of the tick that begins at 16 s, and gets what is left of that one.
    assert times(lights[2], 9.5) == [10, 11, 12, 16.5, *range(17, 25)]
    assert transitions(lights[2], 9.5) == [1.0] * 3 + [0.5] + [1.0] * 8
    # From then on, it has the colours that it would have had without the stall.
    assert colors(lights[2], 16.5) == colors(lights[1], 15)[:-1]
    # Three commands were under way at the same time, and never more.
    assert lights[2].most_busy == 3
    # Nobody has waited for it.
    for number in (0, 1, 3, 4):
        assert times(lights[number], 9.5) == [*range(10, 25)]
    assert [fixture.late_fades for fixture in runtime.fixtures] == [0, 0, 1, 0, 0]
    assert [fixture.ticks_skipped for fixture in runtime.fixtures] == [0, 0, 3, 0, 0]
    await stop(hass, clock)


async def test_a_light_that_is_back_just_before_a_tick_waits_for_it(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(9.5)
    lights[0].latency = 3.85  # for three commands
    await clock.passes(4)
    lights[0].latency = 0.3

    await clock.passes(4)

    # At 13.85 s, no light can make a fade out of what is left of the tick.
    assert times(lights[0], 9.5) == [10, 11, 12, 14, 15, 16, 17]
    assert {*transitions(lights[0], 9.5)} == {1.0}
    assert runtime.fixtures[0].ticks_skipped == 1
    await stop(hass, clock)


async def test_answers_wake_nobody(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, latency=0.3)
    runtime = await start(hass, lights)
    await clock.passes(9.5)
    rounds = 0
    planned = runtime._planned

    def counted(*args: Any) -> Any:
        nonlocal rounds
        rounds += 1
        return planned(*args)

    runtime._planned = counted  # type: ignore[method-assign]
    await clock.passes(20)

    # There is a round for each tick. Otherwise it would be six of them, and the processor of a home
    # server has other things to do (K5).
    assert rounds == pytest.approx(20, abs=1)
    await stop(hass, clock)


async def test_a_light_that_fails_is_told_again_and_counts_as_late(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    runtime = await start(hass, lights)
    await clock.passes(7.5)
    lights[0].error = HomeAssistantError("no route")
    await clock.passes(0.9)
    lights[0].error = None
    await clock.passes(4)

    # It fails at 8.3 s, and has to be told everything, in case it has shown something else.
    assert times(lights[0], 8) == [8, 8.3, 9, 10, 11, 12]
    again = told(lights[0], 8.3)[0].data
    assert again == {**told(lights[0], 8)[0].data, "brightness": 255, "transition": 0.7}
    assert [fixture.late_fades for fixture in runtime.fixtures] == [1, 0]
    assert times(lights[1], 8) == [8, 9, 10, 11, 12]
    await stop(hass, clock)


async def test_a_light_that_keeps_failing_gets_some_rest(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    lights[0].error = HomeAssistantError("no route")
    await start(hass, lights)

    await clock.passes(60)

    # After each failure it is left alone twice as long, and then until there is time for a fade.
    gaps = [later - earlier for earlier, later in pairwise(times(lights[0]))]
    assert gaps[0] == pytest.approx(0.3)
    for gap, rest in zip(gaps[1:5], (1, 2, 4, 8), strict=True):
        assert rest + 0.3 <= gap <= rest + 0.3 + 0.21
    lights[0].error = None
    await clock.passes(20)
    # At the end it is told again, and then follows as if nothing had been.
    back = times(lights[0], 60)
    assert [at for at in back if at >= 70] == [*range(70, 81)]
    await stop(hass, clock)


async def test_a_light_that_never_answers_is_given_up_on(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    lights[0].latency = 1000
    runtime = await start(hass, lights)

    await clock.passes(CALL_TIMEOUT - 1)
    assert times(lights[0]) == [0, 1, 2]
    lights[0].latency = 0.3
    await clock.passes(7.5)

    assert CALL_TIMEOUT == 10
    # The three that it never answered are called off one by one. They were sent before anybody
    # could know, so they are one failure and not three, and there is no pause.
    assert times(lights[0]) == pytest.approx([0, 1, 2, *range(10, 17)], abs=0.01)
    assert runtime.fixtures[0].failed == 3
    assert times(lights[1]) == [*range(1, 17)]
    await stop(hass, clock)


async def test_commands_that_fail_together_are_one_failure(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    lights = lights_of(clock, 2, latency=1.5)
    runtime = await start(hass, lights)
    await clock.passes(9.6)
    lights[0].error = HomeAssistantError("no route")
    await clock.passes(2)  # so the two commands fail that were sent at 9 and at 10 s
    lights[0].error, lights[0].latency = None, 0.3

    await clock.passes(6)

    # It is told everything again when the first of them has failed, which is at 10.5 s.
    assert runtime.fixtures[0].failed == 2
    again = told(lights[0], 10.4)[0]
    assert (again.at - clock.begin, again.data["transition"]) == (10.5, 0.5)  # type: ignore[attr-defined]
    assert "brightness" in again.data
    assert times(lights[0], 10.6) == [*range(11, 18)]  # and there is no pause after that
    assert not [line for line in caplog.messages if "does not take commands" in line]
    await stop(hass, clock)


@pytest.mark.parametrize("pace", [0.5, 1])
async def test_a_report_that_comes_later_is_the_answer_to_its_own_command(
    hass: HomeAssistant, clock: FakeTime, pace: float
) -> None:
    lights = lights_of(clock, 2, latency=0)
    lights[0].reports_after = 0.7
    runtime = await start(hass, lights)
    await control(hass, PACE, pace)
    await clock.passes(2)

    await clock.passes(10 - 0.01)

    # At half a second, there always is another command between the two.
    begin = times(lights[0], 2)[0]
    assert times(lights[0], 2) == pytest.approx([begin + pace * n for n in range(round(10 / pace))])
    assert {round(latency, 3) for latency in runtime.fixtures[0].latencies} == {0.7}
    assert runtime.fixtures[0].answered == pytest.approx(runtime.fixtures[0].sent, abs=2)
    await stop(hass, clock)


async def test_a_state_that_nobody_has_asked_for_is_no_answer(
    hass: HomeAssistant, clock: FakeTime, monkeypatch: pytest.MonkeyPatch
) -> None:
    lights = lights_of(clock, 2, latency=0)
    monkeypatch.setattr(lights[0], "_report", lambda *_: None)
    runtime = await start(hass, lights)
    await control(hass, PACE, 30)
    await clock.passes(65)
    assert runtime.fixtures[0].sent > 2

    lights[0].async_write_ha_state()  # because somebody else has done something to the light
    await settle()

    assert (runtime.fixtures[0].answered, runtime.fixtures[0].latency) == (0, None)
    await stop(hass, clock)


async def test_a_light_that_says_nothing_at_all_still_follows(
    hass: HomeAssistant, clock: FakeTime, monkeypatch: pytest.MonkeyPatch
) -> None:
    lights = lights_of(clock, 2, latency=0)
    monkeypatch.setattr(lights[0], "_report", lambda *_: None)
    runtime = await start(hass, lights)

    await clock.passes(100)
    await control(hass, PACE, 0.5)
    await clock.passes(100.2)

    # Nobody waits for it, at half a second per spot either.
    assert times(lights[0]) == [*range(101), *(100.5 + n / 2 for n in range(200))]
    assert runtime.fixtures[0].late_fades == 0
    assert runtime.fixtures[0].answered == 0
    await stop(hass, clock)


async def test_a_quick_light_that_stops_reporting_does_not_wait_for_the_next_tick(
    hass: HomeAssistant, clock: FakeTime, monkeypatch: pytest.MonkeyPatch
) -> None:
    light = FakeLight("l0", clock, fades=False)  # it reports at once, so it gets many steps
    await start(hass, [light], palette="Rainbow")
    await clock.passes(2.5)
    await control(hass, PACE, 10)  # so this tick lasts for five more seconds
    await clock.passes(2)
    assert len(times(light, 3.55)) == 10

    monkeypatch.setattr(light, "_report", lambda *_: None)
    await clock.passes(2.9)

    # Nobody knows whether it takes its commands. So it gets no more than three in a second, but it
    # does not have to stand still for the rest of the tick either.
    expected = [4.6, 4.7, 4.8, 5.6, 5.7, 5.8, 6.6, 6.7, 6.8]
    assert times(light, 4.55) == pytest.approx(expected, abs=0.01)
    await stop(hass, clock)


async def test_a_light_that_comes_back_joins_in_at_once(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(5.5)
    lights[0].goes(available=False)
    await clock.passes(4)
    assert times(lights[0], 5.5) == []

    lights[0].goes(available=True)
    await clock.passes(3)

    # Half a second is left of the tick, and nobody knows what has happened to it. So it is told
    # one thing after the other, like one that is off. What it hears of the next tick waits for it.
    assert times(lights[0], 5.5) == [9.5, 9.8, 10.1, 10.4, 11, 12]
    assert [call_.data for call_ in told(lights[0], 9.5)[:5]] == [
        {},
        {"rgb_color": RAINBOW[9 % 6], "transition": 0},
        {"brightness": 255, "transition": 0},
        {"rgb_color": RAINBOW[10 % 6], "transition": 0.6},
        {"rgb_color": RAINBOW[11 % 6], "transition": 1},
    ]
    assert times(lights[1], 5.5) == [6, 7, 8, 9, 10, 11, 12]
    assert runtime.fixtures[0].late_fades == 0  # nobody can be late who was not there
    await stop(hass, clock)


async def test_a_light_that_cannot_fade_goes_in_steps(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("l0", clock, fades=False, latency=0.1)
    await start(hass, [light, *lights_of(clock, 2)[1:]], palette="Rainbow")

    await clock.passes(12.5)

    # A network that two lights share has room for five commands to each of them in a second.
    assert times(light, 6) == pytest.approx([6 + number / 5 for number in range(33)])
    assert not any("transition" in call_.data for call_ in told(light))
    # At the end of a tick, it is where a light that fades is too. In between, it is on its way.
    ends = [call_.data["rgb_color"] for call_ in told(light, 6)][4::5]
    assert ends == [RAINBOW[tick % 6] for tick in range(6, 12)]
    assert told(light, 6)[1].data["rgb_color"] == (255, 0, 153)  # from magenta to red
    await stop(hass, clock)


# --- changes --------------------------------------------------------------------------------------


async def test_another_pace_holds_from_the_next_tick_and_moves_nothing(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(9.5)
    phase = runtime.look["native"]["phase"]

    await control(hass, PACE, 2)
    await clock.passes(8)

    # Half of the tick is done, so half of the longer one is left. Nobody is told anything else
    # before it ends, and then comes the colour that would have come anyway.
    assert runtime.look["native"]["phase"] > phase
    assert times(lights[0], 9.1) == [10.5, 12.5, 14.5, 16.5]
    assert transitions(lights[0], 9.1) == [2.0] * 4
    assert colors(lights[0]) == [RAINBOW[tick % 6] for tick in range(14)]
    assert (state(hass, PACE), attribute(hass, "seconds_per_spot")) == ("2.0", 2)
    await stop(hass, clock)


async def test_the_master_speed_changes_the_pace_too(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 2)
    await start(hass, lights)
    await clock.passes(9.5)

    await call(hass, "fauxled.set_speed", master_speed=2)
    await clock.passes(1.5)

    assert times(lights[0], 9.1) == [9.75, 10.25, 10.75]
    await sensors_update(hass)
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 0.5
    assert attribute(hass, "seconds_per_spot") == 1  # what the user has asked for
    await stop(hass, clock)


async def test_a_change_waits_for_the_next_tick(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await clock.passes(8.5)

    await call(hass, "fauxled.set_palette", palette="* Color 1")
    await call(hass, "fauxled.set_colors", color1=[0, 0, 255])
    await clock.passes(3)

    # No light gets a second command in a tick, whatever the user does. The last one is blue by now.
    assert [times(light, 8.1) for light in lights] == [[9]] * 4 + [[]]
    assert {light.colors[-1] for light in lights} == {(0, 0, 255)}
    await stop(hass, clock)


async def test_a_change_does_not_wait_for_a_tick_that_is_far_away(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    await start(hass, lights, **STILL)
    await clock.passes(3)
    await control(hass, PACE, 30)
    await clock.passes(5)

    await call(hass, "light.turn_on", rgb_color=[0, 0, 255], transition=8)
    await clock.passes(1)

    assert [times(light, 7) for light in lights] == [[8], [8]]
    assert [light.last["transition"] for light in lights] == [8, 8]
    await stop(hass, clock)


@pytest.mark.parametrize(
    ("direction", "red"),
    [
        ("forward", "0 1 2 3 4 - 0 1 2 3 4 -"),
        ("backward", "4 3 2 1 0 - 4 3 2 1 0 -"),
        # Two lights that are as far from the middle as each other do the same.
        ("center_out", "2 13 04 - - - 2 13 04 - - -"),
        ("edges_in", "04 13 2 - - - 04 13 2 - - -"),
        # The wave turns after six ticks, which is once the whole ring has come in, and takes the
        # same way back.
        ("back_and_forth", "0 1 2 3 4 - 0 - 4 3 2 1"),
    ],
)
async def test_every_direction_can_be_chosen(
    hass: HomeAssistant, clock: FakeTime, direction: str, red: str
) -> None:
    lights = lights_of(clock)
    await add_strip(hass, *lights)
    assert (state(hass, DIRECTION), attribute(hass, "options", DIRECTION)) == (
        "forward",
        [*DIRECTIONS],
    )
    await control(hass, DIRECTION, direction)
    await call(hass, "fauxled.set_palette", palette="Rainbow")
    await call(hass, "light.turn_on", effect="Runner Wave")
    clock.begin = clock.now  # type: ignore[attr-defined]

    await clock.passes(11.5)

    assert (state(hass, DIRECTION), attribute(hass, "direction")) == (direction, direction)
    # Which lights turn red in each tick.
    arrivals = {
        (at, number)
        for number, light in enumerate(lights)
        for at, call_ in zip(times(light), told(light), strict=True)
        if call_.data.get("rgb_color") == RAINBOW[0]
    }
    assert [
        "".join(str(number) for number in range(5) if (at, number) in arrivals) or "-"
        for at in range(12)
    ] == red.split()
    await stop(hass, clock)


async def test_the_brightness_of_the_strip_does_not_wait_for_a_colour(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, **STILL)
    await clock.passes(100)

    await call(hass, "light.turn_on", brightness=51)
    await clock.passes(10)

    for light in lights:
        assert times(light, 100) == [100]
        # The colour stays, and only the brightness changes.
        assert told(light, 100)[0].data == {"brightness": 51, "transition": 1.0}
    await stop(hass, clock)


async def test_whoever_changes_the_level_is_heard_at_once(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights, **STILL)
    await clock.passes(100.4)

    runtime.async_turn_on(51)
    await clock.passes(2)

    # The usual change takes three quarters of a second, so its end is in the next tick.
    assert [times(light, 100) for light in lights] == [[100.4, 101]] * 5
    assert [transitions(light, 100) for light in lights] == [[0.6, 1.0]] * 5
    assert {light.last["brightness"] for light in lights} == {51}
    await stop(hass, clock)


async def test_a_moving_effect_goes_on_at_another_brightness(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2)
    await start(hass, lights)
    await clock.passes(9.5)

    await call(hass, "light.turn_on", brightness=155, transition=2.5)
    await clock.passes(5)

    # It is part of the next commands, until the brightness is there after 2.5 s. Then nobody
    # mentions it any more.
    light = lights[0]
    assert times(light, 9.1) == [10, 11, 12, 13, 14]
    dimmed = [call_.data.get("brightness") for call_ in told(light, 9.1)]
    assert dimmed == [195, 155, None, None, None]
    assert colors(light, 9.1) == [RAINBOW[tick % 6] for tick in range(10, 15)]
    await stop(hass, clock)


async def test_a_strip_that_is_switched_on_with_a_transition_comes_up_from_dark(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, **STILL)
    await clock.passes(5)
    await stop(hass, clock)
    clock.begin = clock.now  # type: ignore[attr-defined]

    await call(hass, "light.turn_on", brightness=200, transition=4)
    await clock.passes(20)

    for light in lights:
        assert told(light)[0].data == {}  # it has to come on first
        levels = [call_.data["brightness"] for call_ in told(light) if "brightness" in call_.data]
        assert levels == sorted(levels)
        assert levels[-1] == 200
        assert times(light)[-1] <= 4
        assert len(levels) in (4, 5)  # one for each tick
    await stop(hass, clock)


async def test_a_strip_that_was_off_goes_on_where_it_stopped(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(9.5)
    await stop(hass, clock)
    assert all(light.calls[-1].service == "turn_off" for light in lights)
    phase = runtime.look["native"]["phase"]
    clock.begin = clock.now  # type: ignore[attr-defined]
    await clock.passes(1000)

    await call(hass, "light.turn_on")
    await clock.passes(3.5)

    assert phase == pytest.approx(9.5, abs=0.51)
    assert runtime.look["native"]["phase"] == pytest.approx(phase + 3.5, abs=0.51)
    for light in lights:
        # All of them at once, and everything is told again, because the lights were off.
        first, color, brightness, *_ = told(light, 1000)
        assert first.at - clock.begin <= 1001  # type: ignore[attr-defined]
        assert first.data == {}
        assert ("rgb_color" in color.data, "brightness" in brightness.data) == (True, True)
    await stop(hass, clock)


async def test_switching_off_does_not_wait_for_a_fade(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await clock.passes(9.5)

    switching = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(1)

    assert switching.done()
    for number, light in enumerate(lights):
        # Behind the off, the fade could go on. So it ends where it is when the light hears of that,
        # which is half a second after it has begun.
        still, off = told(light, 9.5)
        assert (times(light, 9.5), off.service) == ([9.5, 9.8], "turn_off")
        color = halfway(RAINBOW[(8 - number) % 6], RAINBOW[(9 - number) % 6])
        assert still.data == {"rgb_color": color, "transition": 0}


# --- plain light and native effects ---------------------------------------------------------------


async def test_a_strip_goes_from_frames_to_ticks_and_back(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2, latency=0.05)
    await start(hass, lights, "Solid")
    await keep_fading(hass)
    await clock.passes(3.02)
    assert state(hass, TICKS) != "unavailable"
    assert lights[0].busy  # it has not answered to the last frame,

    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(3.05)

    # and the effect begins at once.
    assert times(lights[0], 3.02) == [3.02, 4.02, 5.02, 6.02]
    assert transitions(lights[0], 3.02) == [1.0] * 4
    assert times(lights[1], 3.07) == [4.02, 5.02, 6.02]

    data = {"effect": "Solid", "rgb_color": (255, 0, 0), "transition": FADING}
    await call(hass, "light.turn_on", **data)
    await clock.passes(3)

    # Frames again, a tenth of a second after its last command at the earliest. All of the light is
    # told: nobody knows how far its fade has come.
    color, brightness, *frames = told(lights[0], 6.07)
    assert color.at - clock.begin == pytest.approx(6.17, abs=0.01)  # type: ignore[attr-defined]
    assert (color.data.keys(), color.data["transition"]) == ({"rgb_color", "transition"}, 0)
    assert (brightness.data.keys(), brightness.data["transition"]) == (
        {"brightness", "transition"},
        0.1,
    )
    assert len(frames) == pytest.approx(28, abs=2)
    # A colour that comes with another brightness does not fade.
    assert {call_.data["transition"] for call_ in frames} == {0.1, 0}
    await stop(hass, clock)


async def test_a_light_that_has_the_colour_already_is_told_it_again(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, latency=0.05)
    await start(hass, lights, "Aurora (native)", palette="* Color 1")
    await call(hass, "fauxled.set_colors", color1=[255, 0, 0])
    await clock.passes(9.95)
    assert max(light.last["brightness"] for light in lights) < 255

    await call(hass, "light.turn_on", effect="Solid")
    await clock.passes(1)

    # In both effects, all lights are red. But all are on their way to another brightness, and what
    # becomes of that if a light only hears of one of the two is up to the light.
    for light in lights:
        color, brightness = (call_.data for call_ in told(light, 9.95))
        assert color == {"rgb_color": (255, 0, 0), "transition": 0.3}
        assert brightness == {"brightness": 255, "transition": 0.45}
        assert light.brightness == 255
    await stop(hass, clock)


async def test_a_playlist_goes_from_ticks_to_frames_and_back(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 3, latency=0.05)
    await start(hass, lights, "Solid")
    await clock.passes(5)
    clock.begin = clock.now  # type: ignore[attr-defined]
    entries = [
        {
            "effect": "Runner Wave",
            "duration": 6,
            "seconds_per_spot": 2,
            "direction": "backward",
            "intensity": 255,
        },
        {"effect": "Solid", "duration": 14},
    ]

    # Solid is only made of frames as long as it fades for longer than a light can do by itself.
    await call(hass, "fauxled.start_playlist", entries=entries, transition=12)
    await clock.passes(5.9)
    assert (attribute(hass, "effect"), attribute(hass, "playlist_entry")) == ("Runner Wave", 1)
    assert (attribute(hass, "seconds_per_spot"), attribute(hass, "intensity")) == (2, 255)
    assert attribute(hass, "playlist") == entries
    assert state(hass, RATE) == "unavailable"
    # Backward, the last light is the first one to come in.
    assert [len(times(light)) for light in lights] == [1, 2, 3]
    assert {*transitions(lights[2])} == {0.3}
    before = len(lights[0].calls)

    await clock.passes(2)
    assert (attribute(hass, "effect"), attribute(hass, "playlist_entry")) == ("Solid", 2)
    # An entry says all that is not as on a new strip.
    assert (attribute(hass, "direction"), attribute(hass, "intensity")) == ("forward", 0)
    assert state(hass, RATE) == "10"
    assert len(lights[0].calls) - before == pytest.approx(19, abs=2)

    await clock.passes(14)
    assert (attribute(hass, "effect"), attribute(hass, "playlist_entry")) == ("Runner Wave", 1)
    # Its first command is that of a tick already, and there is not one more frame.
    assert max(transitions(lights[2], 6.5)[:100]) == 0.1
    begin = times(lights[2], 19)[0]
    assert begin == pytest.approx(20, abs=0.1)
    assert {*transitions(lights[2], begin)} == {0.3}
    await stop(hass, clock)


async def test_from_plain_white_a_light_jumps_to_its_first_colour(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [
        FakeLight(name, clock, modes=("color_temp", "xy"), latency=0.2) for name in ("a", "b")
    ]
    await start(hass, lights, "Solid")
    await call(hass, "light.turn_on", color_temp_kelvin=3000)
    await clock.passes(3)
    assert attribute(hass, "color_mode", "light.a") == "color_temp"

    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(5)

    # It makes the two with other LEDs, and cannot fade from the one to the other (S4).
    for light in lights:
        first, *others = told(light, 3)
        assert "xy_color" in first.data
        assert first.data["transition"] == 0
        assert {call_.data["transition"] for call_ in others} == {1.0}
    await stop(hass, clock)


async def test_a_native_effect_listens_to_answers_whatever_the_user_has_chosen(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2, latency=0)
    for light in lights:
        light.reports_after = 0.4
    runtime = await start(hass, lights, "Solid", delivery_mode="send_only")
    await clock.passes(3)
    assert attribute(hass, "delivery_mode") == "send_only"

    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(12)

    assert attribute(hass, "delivery_mode") == "readback"
    assert state(hass, MODE) == "unavailable"
    assert runtime.delivery_mode == "send_only"  # which is not forgotten
    assert runtime.fixtures[0].latency == pytest.approx(0.4)
    assert attribute(hass, "delivery_mode", "sensor.shelf_highest_latency") == "readback"
    await call(hass, "light.turn_on", effect="Solid")
    await clock.passes(2)
    assert (attribute(hass, "delivery_mode"), state(hass, MODE)) == ("send_only", "send_only")
    assert runtime.fixtures[0].latency == 0
    await stop(hass, clock)


async def test_it_listens_too_if_it_was_chosen_while_the_strip_was_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 2, latency=0)
    for light in lights:
        light.reports_after = 0.4
    entry = await add_strip(hass, *lights, delivery_mode="send_only")
    (fixture, _) = entry.runtime_data.fixtures

    for effect, latency in (("Runner Wave", 0.4), ("Solid", 0), ("Aurora (native)", 0.4)):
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


# --- what the user sees ---------------------------------------------------------------------------


async def test_the_pace_is_a_number_of_seconds_in_tenths(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, *lights_of(clock, 1))

    pace = hass.states.get(PACE)
    assert pace is not None
    names = ("min", "max", "step", "mode", "unit_of_measurement")
    assert (pace.state, *(pace.attributes[name] for name in names)) == (
        "1.0",
        0.1,
        60.0,
        0.1,
        "box",
        "s",
    )
    for seconds in (0.5, 2.5, 1.3):
        await control(hass, PACE, seconds)
        assert attribute(hass, "seconds_per_spot") == seconds


async def test_the_intensity_is_a_slider_like_that_of_wled(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await start(hass, lights_of(clock, 1))

    slider = hass.states.get(INTENSITY)
    assert slider is not None
    names = ("min", "max", "step", "mode", "friendly_name")
    assert (slider.state, *(slider.attributes[name] for name in names)) == (
        "0",
        0,
        255,
        1,
        "slider",
        "Shelf Intensity",
    )
    await call(hass, "fauxled.set_effect", effect="Solid")
    assert state(hass, INTENSITY) == "unavailable"  # plain light has none
    await stop(hass, clock)


async def test_the_strip_says_which_controls_a_native_effect_has(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await start(hass, lights_of(clock, 1), "runner wave")

    assert attribute(hass, "effect") == "Runner Wave"
    usual = ["palette", "seconds_per_spot", "direction", "intensity"]
    assert [*attribute(hass, "controls")] == usual
    await call(hass, "fauxled.set_effect", effect="aurora (native)")
    assert [*attribute(hass, "controls")] == [*usual, "softness", "depth", "width"]
    await call(hass, "fauxled.set_effect", effect="candle")
    flame = ["color1", "color2", "seconds_per_spot", "intensity", "width"]
    assert [*attribute(hass, "controls")] == flame
    await stop(hass, clock)


async def test_a_rainbow_has_no_colour_of_its_own(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 2)
    await start(hass, lights)
    assert attribute(hass, "color_mode") == "brightness"

    await call(hass, "fauxled.set_palette", palette="* Color Gradient")
    assert attribute(hass, "color_mode") == "rgb"
    await call(hass, "light.turn_on", effect="Aurora (native)")
    assert attribute(hass, "color_mode") == "rgb"
    await call(hass, "fauxled.set_palette", palette="Default")
    await call(hass, "light.turn_on", effect="Candle")
    assert attribute(hass, "color_mode") == "rgb"  # a flame has the colour of the strip
    await stop(hass, clock)


async def test_what_has_no_meaning_for_ticks_is_not_available(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Solid")
    for_frames, for_fades = (RATE, MODE, TICKS), (ON_TIME,)
    assert "unavailable" not in [state(hass, name) for name in for_frames]
    assert [state(hass, name) for name in for_fades] == ["unavailable"]

    await call(hass, "light.turn_on", effect="Runner Wave")
    assert [state(hass, name) for name in for_frames] == ["unavailable"] * 3
    assert "unavailable" not in [state(hass, name) for name in for_fades]
    assert "unavailable" not in [state(hass, name) for name in (PACE, DIRECTION, INTENSITY)]
    await control(hass, RATE, 5)  # Home Assistant leaves out what is not available

    await stop(hass, clock)  # so that it can be set for the next time
    assert [state(hass, name) for name in (RATE, MODE)] == ["10", "readback"]
    assert state(hass, ON_TIME) == "unavailable"


async def test_a_sensor_says_how_many_fades_are_on_time(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await clock.passes(17)
    await sensors_update(hass)

    assert state(hass, ON_TIME) == "100"
    facts = {
        "seconds_per_spot": 1,
        "transition": 1,
        "commands_per_second": 5,
        "commands_per_second_measured": pytest.approx(5, abs=0.5),
        "ticks_skipped": 0,
    }
    shown = hass.states.get(ON_TIME)
    assert shown is not None
    assert facts.items() <= shown.attributes.items()

    lights[0].latency = 1.6  # A slow answer makes nobody late,
    await clock.passes(3)
    await sensors_update(hass)
    assert (state(hass, ON_TIME), attribute(hass, "ticks_skipped", ON_TIME)) == ("100", 0)

    lights[0].latency = 4.5  # but whoever answers nothing misses a tick, and is late for the next
    await clock.passes(4.4)
    lights[0].latency = 0.3
    await clock.passes(8)
    await sensors_update(hass)

    assert state(hass, ON_TIME) == "99"  # one of the last hundred was late
    assert attribute(hass, "ticks_skipped", ON_TIME) == 1
    await stop(hass, clock)


async def test_the_real_pace_is_known_at_once_after_a_change(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 1

    # Nobody has to wait for the next look at the sensors, which can take 30 s.
    await control(hass, PACE, 0.7)
    await settle()
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 0.7
    await control(hass, "number.shelf_master_speed", 0.5)
    await settle()
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 1.4
    await control(hass, INTENSITY, 255)
    await settle()
    assert attribute(hass, "transition", ON_TIME) == 0.3
    await call(hass, "fauxled.set_effect", effect="Solid")
    await settle()
    for name in ("seconds_per_spot", "transition"):
        assert attribute(hass, name, ON_TIME) is None  # it has no fades
    await stop(hass, clock)


async def test_only_a_pace_that_could_flash_is_not_kept(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await control(hass, PACE, 0.1)
    await call(hass, "fauxled.set_speed", master_speed=2)
    await clock.passes(30)
    await sensors_update(hass)

    # Half a second is the shortest tick, and nothing but that stands in the way.
    assert attribute(hass, "seconds_per_spot") == 0.1
    assert attribute(hass, "seconds_per_spot", ON_TIME) == 0.5
    assert {*transitions(lights[0], 5)} == {0.5}
    assert attribute(hass, "ticks_skipped", ON_TIME) == 0
    await stop(hass, clock)


async def test_the_diagnostics_tell_how_a_native_effect_is_played(
    hass: HomeAssistant, hass_client: Any, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    lights = lights_of(clock, 5, latency=0.05)
    entry = await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect="Solid")
    await clock.passes(3)
    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(12.5)  # when no command is under way

    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert report["tick_rate"] == 0  # there are no frames any more
    assert report["native"] == {
        "seconds_per_spot": 1,
        "transition": 1,
        "commands_per_second": 5,
        "commands_per_second_measured": pytest.approx(55 / 12.5, abs=0.1),
        "fades_on_time": 1,
    }
    counters = {"fades": 13, "late_fades": 0, "ticks_skipped": 0}
    assert report["lights"][0].items() >= counters.items()
    assert report["strip"]["native"]["phase"] == pytest.approx(12, abs=0.1)
    await stop(hass, clock)
    assert (await get_diagnostics_for_config_entry(hass, hass_client, entry))["native"] is None


# --- the rest of the integration ------------------------------------------------------------------


async def test_a_native_effect_goes_on_after_a_restart(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    strip = Strip([f"light.l{i}" for i in range(5)])
    strip.select("FAUXLED_RUNNER_WAVE")
    strip.let_pass(9250)
    saved = {"on": True, "brightness": 90, "strip": strip.snapshot()}
    mock_restore_cache_with_extra_data(hass, [(State("light.shelf", "on"), saved)])
    lights = lights_of(clock, latency=0)

    await add_strip(hass, *lights)
    clock.begin = clock.now  # type: ignore[attr-defined]
    await clock.passes(3)

    # A quarter of the tick was done, so the next one is due after three quarters. All lights are
    # there from the beginning: the effect does not have to come in again.
    assert [times(light) for light in lights] == [[0, 0.75, 1.75, 2.75]] * 5
    assert told(lights[0])[0].data["brightness"] == 90
    assert attribute(hass, "effect") == "Runner Wave"
    await stop(hass, clock)


async def test_the_self_test_plays_native_effects_too(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock)
    await start(hass, lights)
    await clock.passes(9)
    names = ["Solid", *reversed(NATIVE)]
    data = {"entity_id": "light.shelf", "effects": names}

    testing = hass.async_create_task(
        hass.services.async_call("fauxled", "self_test", data, blocking=True, return_response=True)
    )
    await clock.passes(25)

    # Two seconds are not enough for an effect to come in one by one, so it is there at once.
    report = (await testing)["light.shelf"]
    assert report["passed"], report
    assert report["effects"] == dict.fromkeys(names, True)
    # Afterwards the strip goes on with what it was doing.
    for light in lights:
        light.calls.clear()
    await clock.passes(9)
    assert attribute(hass, "effect") == "Runner Wave"
    assert {len(light.calls) for light in lights} == {9}
    await stop(hass, clock)


async def test_home_assistant_can_stop_while_a_native_effect_sleeps(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, **STILL)
    await clock.passes(60)

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await settle()

    names = [task.get_name() for task in asyncio.all_tasks()]
    assert not [name for name in names if "Shelf: animation" in name]


async def test_home_assistant_can_stop_while_the_lights_have_yet_to_answer(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, latency=0.8)
    await start(hass, lights, palette="Rainbow")
    await control(hass, PACE, 0.5)
    await clock.passes(10.1)
    assert [light.busy for light in lights] == [2] * 5

    # It ends every command before it tells anybody that it stops.
    async with asyncio.timeout(5):
        await hass.async_stop(force=True)

    assert not any(light.busy for light in lights)
    assert not [task for task in asyncio.all_tasks() if "Shelf" in task.get_name()]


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
