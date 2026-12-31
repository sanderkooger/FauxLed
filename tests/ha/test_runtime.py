"""The frame loop: pace, slow and failing lights, and lights that come and go (S, K, T5)."""

import asyncio
import logging
import threading
from collections.abc import Callable
from datetime import timedelta
from itertools import pairwise
from typing import Any

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.fauxled.adapters import Capabilities
from custom_components.fauxled.fixture import CALL_TIMEOUT
from custom_components.fauxled.runtime import Runtime
from fakes import (
    FADING,
    FakeLight,
    FakeTime,
    add_lights,
    add_strip,
    call,
    control,
    keep_fading,
    settle,
)
from fauxled.engine import Strip
from harness import MockConfigEntry, async_fire_time_changed

RATE = "number.shelf_frame_rate"


def lights_of(clock: FakeTime, *latencies: float) -> list[FakeLight]:
    return [FakeLight(f"l{i}", clock, latency=latency) for i, latency in enumerate(latencies)]


async def start(hass: HomeAssistant, *lights: FakeLight, still: bool = False) -> Runtime:
    """Set up a strip, let it fade or stand still, and forget the commands of the first second."""
    entry = await add_strip(hass, *lights)
    runtime: Runtime = entry.runtime_data
    await (call(hass, "light.turn_on") if still else keep_fading(hass))
    clock = lights[0].time
    assert clock is not None
    await clock.passes(1)
    for light in lights:
        light.calls.clear()
    return runtime


def counts(runtime: Runtime) -> list[tuple[int, int, int, int]]:
    return [(f.sent, f.skipped, f.dropped, f.failed) for f in runtime.fixtures]


# --- pace (S2, K1, K2) ----------------------------------------------------------------------------


async def test_every_light_gets_every_frame(hass: HomeAssistant, clock: FakeTime) -> None:
    first, *others = lights = lights_of(clock, 0, 0, 0)
    await start(hass, *lights)

    await clock.passes(1)

    assert [len(light.calls) for light in lights] == [10, 10, 10]
    assert len({*first.colors}) == 10
    assert [light.colors for light in others] == [first.colors] * 2


async def test_frames_follow_each_other_ten_times_a_second(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0)
    await start(hass, *lights)

    await clock.passes(16)

    times = [call.at for call in light.calls]
    assert len(times) == 160
    assert times == pytest.approx([times[0] + 0.1 * i for i in range(160)])  # and do not drift


async def test_a_frame_reaches_all_lights_at_once(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, *[0.04] * 8)
    await start(hass, *lights)

    await clock.passes(2)

    frames = zip(*([call.at for call in light.calls] for light in lights), strict=True)
    assert all(len(set(times)) == 1 for times in frames)


async def test_each_command_lasts_until_the_next_one(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 0, 0.13, 0.31)
    await start(hass, *lights)

    await clock.passes(4)

    for light, gap in zip(lights, (0.1, 0.2, 0.4), strict=True):
        times = [call.at for call in light.calls]
        assert [b - a for a, b in pairwise(times)] == pytest.approx([gap] * (len(times) - 1))
        assert {call.data["transition"] for call in light.calls[-5:]} == {gap}


@pytest.mark.parametrize("rate", [1, 3, 5, 10])
async def test_the_user_can_have_fewer_frames(
    hass: HomeAssistant, clock: FakeTime, rate: int
) -> None:
    (light,) = lights = lights_of(clock, 0)
    runtime = await start(hass, *lights)

    await control(hass, RATE, rate)
    await clock.passes(2)
    light.calls.clear()
    await clock.passes(10)

    assert len(light.calls) == 10 * rate
    assert {call.data["transition"] for call in light.calls} == {round(1 / rate, 3)}
    assert runtime.tick_rate == pytest.approx(rate)
    assert float(hass.states.get(RATE).state) == rate


async def test_a_slow_light_keeps_up_at_any_frame_rate(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 0, 0.13, 0.31)
    await start(hass, *lights)

    await control(hass, RATE, 5)
    await clock.passes(6)

    for light, gap in zip(lights, (0.2, 0.2, 0.4), strict=True):
        times = [call.at for call in light.calls[-6:]]
        assert [b - a for a, b in pairwise(times)] == pytest.approx([gap] * 5)
        assert {call.data["transition"] for call in light.calls[-5:]} == {gap}


async def test_another_frame_rate_does_not_make_the_colours_jump(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0)
    begin = clock.now
    await start(hass, *lights)

    for rate in (1, 10, 2, 7):
        await control(hass, RATE, rate)
        await clock.passes(2.95)
    await clock.passes(FADING)

    # Time goes on at the same pace, whatever happens to the frames.
    assert light.calls[-1].at - begin == pytest.approx(FADING, abs=1 / 7)
    # No command comes later than the light needs to get to the colour before it.
    ends = [(call.at, call.at + call.data["transition"]) for call in light.calls]
    assert len(ends) > 90
    assert all(start <= end + 1e-3 for (_, end), (start, _) in pairwise(ends))


async def test_a_late_frame_is_not_made_up_for(hass: HomeAssistant, clock: FakeTime) -> None:
    (light,) = lights = lights_of(clock, 0)
    await start(hass, *lights)

    clock.now += 5  # as if Home Assistant was busy with something else
    await clock.passes(0.95)

    assert len(light.calls) == 10


async def test_colours_depend_on_the_time_and_not_on_the_frames(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0)
    begin = clock.now
    await start(hass, *lights)

    await clock.passes(3)
    clock.now += 2.5
    await clock.passes(FADING)

    assert light.calls[-1].at - begin == pytest.approx(FADING, abs=0.1)


# --- slow lights (S6) -----------------------------------------------------------------------------


async def test_a_slow_light_never_has_two_commands_at_once(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    fast, slow = lights = lights_of(clock, 0, 0.45)
    runtime = await start(hass, *lights)
    dropped = runtime.fixtures[1].dropped

    await clock.passes(5)

    assert slow.most_busy == 1
    assert len(slow.calls) == 10
    assert runtime.fixtures[1].dropped - dropped == 40
    # It does not hold up the other light.
    assert len(fast.calls) == 50
    assert runtime.fixtures[0].dropped == 0


async def test_frames_are_dropped_and_never_queued(hass: HomeAssistant, clock: FakeTime) -> None:
    fast, slow = lights = lights_of(clock, 0, 0.45)
    await start(hass, *lights)

    await clock.passes(5)

    # In Solid, both lights show the same at any moment. So whatever the slow light is told is what
    # the fast one is told at that very moment, and not something older.
    assert len(slow.calls) > 3
    for command in slow.calls:
        told = [call.data["rgb_color"] for call in fast.calls if call.at <= command.at + 1e-6]
        assert command.data["rgb_color"] == told[-1]


async def test_the_last_colour_arrives_even_if_the_light_was_busy(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0.9)
    await start(hass, *lights, still=True)
    await clock.passes(3)  # until it has joined in
    light.calls.clear()

    await call(hass, "light.turn_on", rgb_color=(255, 0, 0), transition=0)
    await clock.passes(0.2)
    await call(hass, "light.turn_on", rgb_color=(0, 0, 255), transition=0)
    await clock.passes(3)

    assert light.colors == [(255, 0, 0), (0, 0, 255)]


async def test_a_light_that_never_answers_does_not_stall_the_strip(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    good, lost = lights = lights_of(clock, 0, 0)
    runtime = await start(hass, *lights)
    lost.latency = 10_000

    await clock.passes(CALL_TIMEOUT - 1)

    assert len(good.calls) == 90
    assert len(lost.calls) == 1
    assert runtime.fixtures[1].failed == 0

    # Then its command is called off, and it gets another chance.
    await clock.passes(1.2)

    assert len(good.calls) == 102
    assert runtime.fixtures[1].failed == 1
    assert runtime.fixtures[1].last_error == "TimeoutError: no answer within 10 seconds"
    assert len(lost.calls) == 2
    assert lost.most_busy == 1


async def test_a_command_is_called_off_only_once(
    hass: HomeAssistant, clock: FakeTime, monkeypatch: pytest.MonkeyPatch
) -> None:
    light = FakeLight("a", clock)
    told, closed = [], []

    async def turn_on(**_data: Any) -> None:
        told.append(clock.now)
        if len(told) == 1:
            try:
                await clock.sleep(10_000)
            finally:
                await clock.sleep(0.5)  # such as closing the connection
                closed.append(clock.now)

    monkeypatch.setattr(light, "async_turn_on", turn_on)
    await start(hass, light)

    await clock.passes(CALL_TIMEOUT + 1)

    assert closed == [pytest.approx(told[0] + CALL_TIMEOUT + 0.5)]
    assert told[1] >= closed[0]


async def test_a_command_to_a_light_that_got_lost_ends_too(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0)
    await start(hass, *lights)
    light.latency = 10_000
    await clock.passes(1)
    light.goes(available=False)

    await clock.passes(CALL_TIMEOUT)

    assert light.busy == 0


async def test_a_light_that_never_answers_can_be_switched_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    _, lost = lights = lights_of(clock, 0, 0)
    runtime = await start(hass, *lights)
    lost.latency = 10_000
    await clock.passes(1)

    switching_off = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(1)
    assert [light.calls[-1].service for light in lights] == ["turn_off", "turn_on"]
    assert not switching_off.done()

    lost.latency = 0
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=CALL_TIMEOUT))
    await settle()

    assert [light.calls[-1].service for light in lights] == ["turn_off", "turn_off"]
    assert switching_off.done()
    assert runtime.fixtures[1].failed == 1
    assert lost.most_busy == 1


@pytest.mark.parametrize(
    ("reports_after", "gap", "latency"),
    [
        (0.25, 0.3, 0.25),  # sent into the network: the answer is the new state
        (30, 1.0, None),  # never confirms anything, so it gets a command a second
    ],
)
async def test_a_command_that_returns_at_once_waits_for_the_new_state(
    hass: HomeAssistant,
    clock: FakeTime,
    reports_after: float,
    gap: float,
    latency: float | None,
) -> None:
    light = FakeLight("a", clock, reports_after=reports_after)
    runtime = await start(hass, light)

    await clock.passes(5)

    times = [call.at for call in light.calls]
    assert [b - a for a, b in pairwise(times)] == pytest.approx([gap] * (len(times) - 1))
    assert runtime.fixtures[0].latency == (None if latency is None else pytest.approx(latency))
    # Let the last reports arrive, so that nothing is left behind.
    off = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(60)
    await off


# --- targets that need no command (S7) ------------------------------------------------------------


async def test_an_unchanged_target_is_not_sent(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    runtime = await start(hass, light, still=True)
    before = counts(runtime)

    await clock.passes(10)

    # Nothing is under way, so there is nothing to skip either.
    assert light.calls == []
    assert counts(runtime) == before


async def test_a_frame_that_only_changes_the_colour_leaves_the_brightness_alone(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await start(hass, light)
    light._attr_brightness = 7  # set at the light itself

    await clock.passes(5)

    assert len(light.calls) == 50
    assert not any("brightness" in call.data for call in light.calls)
    assert hass.states.get("light.a").attributes["brightness"] == 7


# --- lights that fail or go away (S8) -------------------------------------------------------------


async def test_a_failing_light_is_tried_less_and_less_often(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    good, bad = lights = lights_of(clock, 0, 0)
    runtime = await start(hass, *lights)
    bad.error = HomeAssistantError("bridge says no")

    await clock.passes(16)

    first = bad.calls[0].at
    assert [round(call.at - first, 1) for call in bad.calls] == [0, 0.1, 1.1, 3.1, 7.1, 15.1]
    assert runtime.fixtures[1].failed == 6
    assert runtime.fixtures[1].last_error == "HomeAssistantError: bridge says no"
    assert len(good.calls) == 160
    (warning,) = [
        record.message
        for record in caplog.records
        if record.levelno >= logging.WARNING and record.name.startswith("custom_components.fauxled")
    ]
    assert "light.l1" in warning
    assert "bridge says no" in warning


async def test_a_light_that_works_again_is_told_everything(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    runtime = await start(hass, light, still=True)
    light.error = HomeAssistantError
    await call(hass, "light.turn_on", rgb_color=(255, 0, 0), transition=0)
    await clock.passes(0.2)
    light.error = None
    light.calls.clear()

    await clock.passes(5)

    assert [call.data for call in light.calls] == [
        {"rgb_color": (255, 0, 0), "transition": 0},
        {"brightness": 255, "transition": 0.75},
    ]
    assert runtime.fixtures[0].failed == 2


async def test_a_lost_light_is_left_alone_and_joins_in_when_it_returns(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    steady, lost = lights = lights_of(clock, 0, 0)
    runtime = await start(hass, *lights)

    lost.goes(available=False)
    await clock.passes(5)

    assert lost.calls == []
    assert len(steady.calls) == 50
    before = counts(runtime)[1]

    lost.goes(available=True)
    await clock.passes(1)

    # Nobody knows what has happened to it. So it is switched on, gets the colour of the moment, and
    # then fades to its brightness. Only after that, it goes on frame by frame (S1).
    first, second, third, fourth = lost.calls[:4]
    assert first.data == {}
    assert second.data.keys() == {"rgb_color", "transition"}
    assert second.data["transition"] == 0
    assert third.data == {"brightness": 255, "transition": 0.75}
    assert fourth.at - first.at == pytest.approx(0.8)
    now = [one.data for one in steady.calls if one.at == pytest.approx(fourth.at)]
    assert now == [fourth.data]  # and that is the colour of this frame, not of an older one
    assert counts(runtime)[1][0] > before[0]


async def test_a_light_that_appears_later_joins_in(hass: HomeAssistant, clock: FakeTime) -> None:
    here, late = lights_of(clock, 0, 0)
    await add_strip(hass, here, fixtures=["light.l0", "light.l1"])
    await keep_fading(hass)
    await clock.passes(1)

    await add_lights(hass, late)
    await clock.passes(1)

    first, second, third, *others = late.calls
    assert first.data == {}  # it was off
    assert second.data.keys() == {"rgb_color", "transition"}
    assert second.data["transition"] == 0
    assert third.data == {"brightness": 255, "transition": 0.75}
    assert others


@pytest.mark.parametrize("rate", [1, 10])
async def test_a_light_fades_in_as_soon_as_it_has_its_colour(
    hass: HomeAssistant, clock: FakeTime, rate: int
) -> None:
    light = FakeLight("a", clock, latency=0.2)
    await add_strip(hass, light, frame_rate=rate)

    await call(hass, "light.turn_on", rgb_color=(255, 0, 0), brightness=100)
    await clock.passes(3)

    # It is on before it hears of its colour. No command waits for a frame, or a slow strip would
    # show the look that the light had before for so long.
    first, second, third = light.calls
    assert first.data == {}
    assert second.data == {"rgb_color": (255, 0, 0), "transition": 0}
    assert third.data == {"brightness": 100, "transition": 0.75}
    assert [one.at - first.at for one in light.calls] == pytest.approx([0, 0.2, 0.4])
    assert light.most_busy == 1


@pytest.mark.parametrize(
    ("light", "commands"),
    [
        (FakeLight("a", fades=False), [{"rgb_color": (255, 0, 0)}, {"brightness": 100}]),
        (FakeLight("a", modes=("brightness",)), [{"brightness": 100, "transition": 0.75}]),
    ],
    ids=["it_cannot_fade", "it_has_no_colour"],
)
async def test_a_light_that_comes_on_only_hears_of_what_it_can_do(
    hass: HomeAssistant, clock: FakeTime, light: FakeLight, commands: list[dict[str, Any]]
) -> None:
    light.time = clock
    await add_strip(hass, light)

    await call(hass, "light.turn_on", rgb_color=(255, 0, 0), brightness=100)
    await clock.passes(3)

    assert [call.data for call in light.calls] == [{}, *commands]


@pytest.mark.parametrize("on", [True, False])
async def test_a_light_that_refuses_a_command_does_not_get_the_next_one(
    hass: HomeAssistant, clock: FakeTime, on: bool
) -> None:
    light = FakeLight("a", clock, latency=0.2, error=HomeAssistantError("bridge says no"), on=on)
    entry = await add_strip(hass, light)

    await call(hass, "light.turn_on", rgb_color=(255, 0, 0), brightness=100)
    await clock.passes(0.45)
    light.error = None
    await clock.passes(3)

    color = {"rgb_color": (255, 0, 0), "transition": 0}
    first, *others = [color] if on else [{}, color]
    # Two attempts have failed, and only the third one goes on.
    assert [call.data for call in light.calls] == [
        *([first] * 3),
        *others,
        {"brightness": 100, "transition": 0.75},
    ]
    assert entry.runtime_data.fixtures[0].failed == 2


async def test_a_strip_that_is_switched_off_while_it_comes_on_stays_dark(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, latency=0.2)
    await add_strip(hass, light)
    await call(hass, "light.turn_on")
    await clock.passes(0.1)

    off = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(3)
    await off

    assert [call.service for call in light.calls] == ["turn_on", "turn_off"]
    assert not light.is_on


@pytest.mark.parametrize("mode", ["readback", "send_only"])
async def test_a_light_that_reports_late_that_it_is_off_is_switched_on_all_the_same(
    hass: HomeAssistant, clock: FakeTime, mode: str
) -> None:
    light = FakeLight("a", clock, reports_after=0.9)
    await add_strip(hass, light, delivery_mode=mode)
    await call(hass, "light.turn_on")
    await clock.passes(5)
    await call(hass, "light.turn_off")
    assert light.is_on  # as far as Home Assistant knows
    light.calls.clear()

    await call(hass, "light.turn_on")
    await clock.passes(3)

    first, second, third = [call.data for call in light.calls]
    assert (first, second.keys()) == ({}, {"rgb_color", "transition"})
    assert third == {"brightness": 255, "transition": 0.75}


@pytest.mark.parametrize("latency", [0, 0.25])
async def test_a_colour_and_a_brightness_fade_one_after_the_other_and_that_is_all(
    hass: HomeAssistant, clock: FakeTime, latency: float
) -> None:
    light = FakeLight("a", clock, modes=("color_temp",), latency=latency)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", color_temp_kelvin=6000, brightness=200)
    await clock.passes(3)
    light.calls.clear()

    changing = {"color_temp_kelvin": 3000, "brightness": 50, "transition": 1}
    await call(hass, "light.turn_on", **changing)
    await clock.passes(60)

    # Some lights can only fade one of the two at a time. So each of them has half of the time, and
    # after that there is nothing more to say.
    assert [call.data for call in light.calls] == [
        {"color_temp_kelvin": 3000, "transition": 0.5},
        {"brightness": 50, "transition": 0.5},
    ]
    first, second = light.calls
    assert second.at - first.at == pytest.approx(latency + 0.5)


async def test_a_light_that_changes_what_it_can_do_is_probed_again(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, modes=("color_temp",))
    await start(hass, light)
    await clock.passes(1)
    assert "color_temp_kelvin" in light.last

    light._attr_supported_color_modes = {"hs"}
    light._attr_color_mode = "hs"
    light.async_write_ha_state()
    await clock.passes(1)

    assert "hs_color" in light.last


async def test_a_light_that_only_reports_its_colour_is_not_probed_again(
    hass: HomeAssistant, clock: FakeTime, monkeypatch: pytest.MonkeyPatch
) -> None:
    lights = lights_of(clock, 0)
    await start(hass, *lights)
    probed = []
    probe = Capabilities.probe
    monkeypatch.setattr(Capabilities, "probe", lambda a: probed.append(a) or probe(a))

    await clock.passes(10)

    assert len(lights[0].calls) == 100
    assert probed == []


async def test_a_light_that_can_only_switch_is_never_touched(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight("a", clock), FakeLight("relay", clock, modes=("onoff",))]
    await start(hass, *lights)
    await clock.passes(5)
    await call(hass, "light.turn_off")

    assert lights[0].calls
    assert lights[1].calls == []


async def test_a_light_group_is_one_pixel(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 0, 0, 0)
    await add_lights(hass, *lights)
    lamp = {"name": "Lamp", "entities": ["light.l0", "light.l1"], "hide_members": False}
    group = MockConfigEntry(
        domain="group", title="Lamp", options={"group_type": "light", "all": False, **lamp}
    )
    group.add_to_hass(hass)
    assert await hass.config_entries.async_setup(group.entry_id)
    await hass.async_block_till_done()
    await add_strip(hass, *lights, fixtures=["light.lamp", "light.l2"])

    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(60)

    first, second, other = (light.colors for light in lights)
    assert len(first) > 10
    assert first == second != other


async def test_a_light_that_was_changed_by_hand_follows_again_from_the_next_change(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0)
    await start(hass, *lights, still=True)

    by_hand = {"entity_id": light.entity_id}
    await hass.services.async_call("light", "turn_off", by_hand, blocking=True)
    await clock.passes(5)
    assert not light.is_on

    await call(hass, "light.turn_on", brightness=100)
    await clock.passes(1)
    assert light.is_on


async def test_clipping_is_reported_once_for_each_light(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    lights = [FakeLight("a", clock, modes=("color_temp",)), FakeLight("b", clock)]
    await start(hass, *lights)

    await clock.passes(30)

    reports = [record.message for record in caplog.records if "cannot show" in record.message]
    assert len(reports) == 1
    assert "light.a" in reports[0]


# --- on and off -----------------------------------------------------------------------------------


async def test_switching_off_stops_the_frames(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 0, 0)
    runtime = await start(hass, *lights)

    await call(hass, "light.turn_off", transition=3)
    await clock.passes(10)

    # The last frame is still fading in, and no fade ever goes on behind an off.
    for light in lights:
        still, off = light.calls
        assert (still.data.keys(), still.data["transition"]) == ({"rgb_color", "transition"}, 0)
        assert (off.service, off.data) == ("turn_off", {"transition": 3})
    assert runtime.tick_rate == 0


async def test_off_comes_after_the_command_that_is_under_way(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0.45)
    await start(hass, *lights)
    await clock.passes(0.7)
    assert light.busy

    off = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(2)

    assert off.done()
    assert light.most_busy == 1
    assert light.calls[-1].service == "turn_off"
    assert not light.is_on


async def test_switching_on_overtakes_switching_off(hass: HomeAssistant, clock: FakeTime) -> None:
    quick, slow = lights = lights_of(clock, 0, 5)
    await start(hass, *lights)

    off = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(0.5)
    await call(hass, "light.turn_on")
    await clock.passes(1)

    assert off.done()
    assert quick.calls[-1].service == "turn_on"
    await clock.passes(15)
    assert slow.calls[-1].service == "turn_on"
    assert slow.most_busy == 1


async def test_a_light_that_was_away_when_the_strip_was_switched_off_is_told_when_it_returns(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 0, 0)
    steady = lights[0]
    runtime = await start(hass, *lights)

    away = lights[1]
    away.goes(available=False)
    await clock.passes(0.5)
    await call(hass, "light.turn_off")
    await clock.passes(1)

    assert steady.calls[-1].service == "turn_off"
    assert away.calls == []  # it heard nothing of the off
    assert away.is_on
    assert runtime.fixtures[1].owes_off

    away.goes(available=True)
    await clock.passes(1)

    assert away.calls[-1].service == "turn_off"
    assert not away.is_on
    assert not any(fixture.owes_off for fixture in runtime.fixtures)


async def test_a_light_that_refuses_to_go_off_is_told_again(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 0, 0)
    runtime = await start(hass, *lights)
    bad = lights[1]
    bad.error = HomeAssistantError("bridge says no")

    await call(hass, "light.turn_off")
    await clock.passes(2)

    assert bad.is_on
    assert runtime.fixtures[1].owes_off
    assert runtime.fixtures[1].failed >= 2  # it was told again after it had refused

    bad.error = None
    await clock.passes(10)

    assert bad.calls[-1].service == "turn_off"
    assert not bad.is_on
    assert not any(fixture.owes_off for fixture in runtime.fixtures)


async def test_a_strip_that_is_switched_on_again_does_not_keep_telling_its_lights_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, 0, 0)
    runtime = await start(hass, *lights)
    lights[1].error = HomeAssistantError("bridge says no")
    await call(hass, "light.turn_off")
    await clock.passes(0.1)
    assert runtime.fixtures[1].owes_off

    lights[1].error = None
    await call(hass, "light.turn_on")
    await clock.passes(5)

    assert [light.calls[-1].service for light in lights] == ["turn_on"] * 2
    assert not any(fixture.owes_off for fixture in runtime.fixtures)


async def test_a_strip_without_reachable_lights_can_still_be_unloaded(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0)
    runtime = await start(hass, *lights)
    light.goes(available=False)
    await clock.passes(1)

    assert await hass.config_entries.async_unload("shelf")
    assert runtime.tick_rate == 0


async def test_unloading_leaves_the_lights_as_they_are(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0)
    await start(hass, *lights)

    assert await hass.config_entries.async_unload("shelf")
    await clock.passes(5)

    assert light.calls == []
    assert light.is_on


# --- the worker thread (K7) -----------------------------------------------------------------------


@pytest.fixture
def drawing_threads(monkeypatch: pytest.MonkeyPatch) -> set[threading.Thread]:
    """Return the threads that draw frames."""
    threads = set()
    advance: Callable[..., Any] = Strip.advance

    def spy(strip: Strip, elapsed_ms: float) -> Any:
        threads.add(threading.current_thread())
        return advance(strip, elapsed_ms)

    monkeypatch.setattr(Strip, "advance", spy)
    return threads


async def test_frames_are_drawn_in_one_thread_that_ends_with_the_strip(
    hass: HomeAssistant, drawing_threads: set[threading.Thread]
) -> None:
    light = FakeLight("a")
    await add_strip(hass, light)
    await call(hass, "light.turn_on")
    await asyncio.sleep(0.35)

    (thread,) = drawing_threads
    assert thread is not threading.main_thread()
    assert thread.is_alive()

    assert await hass.config_entries.async_unload("shelf")
    assert not thread.is_alive()


async def test_the_thread_ends_when_home_assistant_stops(
    hass: HomeAssistant, drawing_threads: set[threading.Thread]
) -> None:
    light = FakeLight("a")
    await add_strip(hass, light)
    await call(hass, "light.turn_on")
    await asyncio.sleep(0.15)

    await hass.async_stop(force=True)

    assert not any(thread.is_alive() for thread in drawing_threads)
    assert light.is_on


async def test_a_light_that_never_answers_does_not_hold_up_the_end_of_home_assistant(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    (light,) = lights = lights_of(clock, 0)
    await start(hass, *lights)
    light.latency = 10_000
    await clock.passes(1)
    assert light.busy == 1  # and Home Assistant would wait for it

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await settle()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=CALL_TIMEOUT))
    await settle()

    assert light.busy == 0


async def test_an_error_while_drawing_ends_the_animation_and_is_logged(
    hass: HomeAssistant,
    clock: FakeTime,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    light = FakeLight("a", clock)
    await start(hass, light)

    def broken(*_args: Any) -> None:
        raise ZeroDivisionError("a bug in an effect")

    monkeypatch.setattr(Strip, "advance", broken)
    await clock.passes(1)

    assert hass.states.get("light.shelf").state == "off"
    assert caplog.text.count("stopped because of an error") == 1
    assert "ZeroDivisionError: a bug in an effect" in caplog.text
