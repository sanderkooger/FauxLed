"""Whether a strip waits for its lights to answer: Readback and Send only (S6, ADR 0011)."""

import json
from dataclasses import dataclass
from datetime import timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.fauxled import runtime
from custom_components.fauxled.runtime import Runtime
from fakes import FADING, FakeLight, FakeTime, add_strip, call, control, keep_fading, settle
from fauxled.engine import Strip
from harness import (
    async_capture_events,
    async_fire_time_changed,
    get_diagnostics_for_config_entry,
)

MODE, LATENCY = "select.shelf_delivery_mode", "sensor.shelf_highest_latency"
READBACK, SEND_ONLY = MODES = ("readback", "send_only")
STRINGS = Path(runtime.__file__).with_name("strings.json")


class Silent(FakeLight):
    """A light that takes every command, and never says what it shows."""

    def _report(self, service: str, data: dict[str, Any]) -> None:
        pass


@dataclass(eq=False)
class Behind(FakeLight):
    """A light that takes every command at once, and then carries out one after the other."""

    done: float = 0  # when it is through with all that it was told so far

    async def _report_later(self, service: str, data: dict[str, Any]) -> None:
        assert self.time is not None
        self.done = max(self.done, self.time.now) + self.reports_after
        await self.time.sleep(self.done - self.time.now)
        self._report(service, data)


async def start(
    hass: HomeAssistant, clock: FakeTime, *lights: FakeLight, **options: Any
) -> Runtime:
    """Let a strip fade from one colour to another, and forget the commands of two seconds."""
    entry = await add_strip(hass, *lights, **options)
    await keep_fading(hass)
    await clock.passes(2)
    for light in lights:
        light.calls.clear()
    strip: Runtime = entry.runtime_data
    return strip


async def stop(hass: HomeAssistant, clock: FakeTime) -> None:
    """Switch the strip off and let the last reports arrive, so that nothing is left behind."""
    switching = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(60)
    await switching


async def sensors_update(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await settle()


def gaps(light: FakeLight) -> list[float]:
    """Return the seconds from each command to the next."""
    return [b.at - a.at for a, b in pairwise(light.calls)]


def every(gap: float, light: FakeLight) -> Any:
    """Return what `gaps` gives if a light gets its commands at this distance."""
    assert len(light.calls) > 3
    return pytest.approx([gap] * (len(light.calls) - 1))


# --- the list on the page of the strip ------------------------------------------------------------


async def test_a_strip_waits_for_its_lights_unless_it_is_told_otherwise(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    entry = await add_strip(hass, FakeLight("a", clock))

    mode = hass.states.get(MODE)
    assert (mode.state, mode.attributes["options"]) == (READBACK, [*MODES])
    assert hass.states.get("light.shelf").attributes["delivery_mode"] == READBACK
    assert "delivery_mode" not in entry.options


async def test_the_strip_says_which_mode_is_on(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))

    for mode in (SEND_ONLY, READBACK):
        await control(hass, MODE, mode)

        assert hass.states.get(MODE).state == mode
        assert hass.states.get("light.shelf").attributes["delivery_mode"] == mode


def test_both_modes_have_a_name_wherever_they_are_shown() -> None:
    texts = json.loads(STRINGS.read_text(encoding="utf-8"))["entity"]
    shown = [
        texts["select"]["delivery_mode"],
        texts["light"]["strip"]["state_attributes"]["delivery_mode"],
        texts["sensor"]["max_latency"]["state_attributes"]["delivery_mode"],
    ]

    assert [*shown[0]["state"]] == [*MODES]
    assert shown == [shown[0]] * 3


# --- when a light gets its next command -----------------------------------------------------------


@pytest.mark.parametrize(("mode", "gap"), [(READBACK, 0.3), (SEND_ONLY, 0.1)])
async def test_only_readback_waits_until_the_light_reports_its_new_state(
    hass: HomeAssistant, clock: FakeTime, mode: str, gap: float
) -> None:
    light = FakeLight("a", clock, reports_after=0.25)
    await start(hass, clock, light, delivery_mode=mode)

    await clock.passes(5)

    assert gaps(light) == every(gap, light)
    assert {call.data["transition"] for call in light.calls[-5:]} == {gap}
    assert light.most_busy == 1
    await stop(hass, clock)


@pytest.mark.parametrize(("mode", "gap"), [(READBACK, 1.0), (SEND_ONLY, 0.1)])
async def test_only_readback_gives_a_light_a_second_to_report(
    hass: HomeAssistant, clock: FakeTime, mode: str, gap: float
) -> None:
    light = Silent("a", clock)
    await start(hass, clock, light, delivery_mode=mode)

    await clock.passes(5)

    assert gaps(light) == every(gap, light)


@pytest.mark.parametrize("mode", MODES)
async def test_a_light_that_answers_within_the_call_is_as_slow_in_both_modes(
    hass: HomeAssistant, clock: FakeTime, mode: str
) -> None:
    # Like the bulbs of the first row in Benchmarks.md: Matter's calls last until the bulb answers.
    light = FakeLight("a", clock, latency=0.531)
    strip = await start(hass, clock, light, delivery_mode=mode)
    (fixture,) = strip.fixtures
    dropped = fixture.dropped

    await clock.passes(6)

    assert gaps(light) == every(0.6, light)
    assert light.most_busy == 1  # one command at a time, and what comes in between is dropped
    assert (len(light.calls), fixture.dropped - dropped) == (10, 50)
    assert fixture.latency == pytest.approx(0.531)


async def test_send_only_still_notices_lights_that_refuse_commands_or_get_lost(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [Silent(name, clock) for name in ("good", "bad", "lost")]
    _, bad, lost = lights
    strip = await start(hass, clock, *lights, delivery_mode=SEND_ONLY)
    accepted = [fixture.accepted for fixture in strip.fixtures]
    bad.error = HomeAssistantError("no route")
    lost.goes(available=False)

    await clock.passes(5)

    assert [len(light.calls) for light in lights] == [50, 4, 0]  # with longer and longer pauses
    assert [fixture.failed for fixture in strip.fixtures] == [0, 4, 0]
    assert strip.fixtures[1].last_error == "HomeAssistantError: no route"
    more = [fixture.accepted - old for fixture, old in zip(strip.fixtures, accepted, strict=True)]
    assert more == [50, 0, 0]


@pytest.mark.parametrize(
    ("mode", "numbers", "behind"), [(READBACK, (67, 0.25, 0), 0.4), (SEND_ONLY, (0, 0, 0), 18.5)]
)
async def test_send_only_does_not_notice_that_a_light_falls_behind(
    hass: HomeAssistant,
    clock: FakeTime,
    mode: str,
    numbers: tuple[int, float, int],
    behind: float,
) -> None:
    light = Behind("a", clock, reports_after=0.25)
    strip = await start(hass, clock, light, delivery_mode=mode)
    (fixture,) = strip.fixtures
    dropped = fixture.dropped
    await clock.passes(10)
    # After twelve seconds, the numbers of Send only are perfect.
    assert (fixture.dropped - dropped, round(fixture.latency or 0, 3), fixture.failed) == numbers

    await call(hass, "light.turn_off")
    off = clock.now
    while light.is_on:
        await clock.passes(0.05)

    # But the light then goes on for another 18, with what it was told in the meantime.
    assert clock.now - off == pytest.approx(behind, rel=0.1, abs=0.15)
    await stop(hass, clock)


async def test_a_lower_frame_rate_keeps_a_light_from_falling_behind(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = Behind("a", clock, reports_after=0.25)
    await start(hass, clock, light, delivery_mode=SEND_ONLY, frame_rate=2)
    await clock.passes(10)

    await call(hass, "light.turn_off")
    await clock.passes(0.8)  # for the last frame, the end of its fade and the off

    assert not light.is_on


# --- changing the mode ----------------------------------------------------------------------------


async def test_the_mode_can_change_during_a_crossfade(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock, reports_after=0.25)
    begin = clock.now
    strip = await start(hass, clock, light)

    for mode, gap in ((SEND_ONLY, 0.1), (READBACK, 0.3), (SEND_ONLY, 0.1)):
        await control(hass, MODE, mode)
        await clock.passes(2)
        light.calls.clear()
        await clock.passes(3)

        assert gaps(light) == every(gap, light)

    assert light.most_busy == 1
    # It went on all the time, at its own pace.
    await clock.passes(FADING)
    assert light.calls[-1].at - begin == pytest.approx(FADING, abs=0.1)
    assert hass.config_entries.async_get_entry("shelf").runtime_data is strip
    await stop(hass, clock)


@pytest.mark.parametrize("mode", MODES)
async def test_a_change_of_the_mode_makes_nothing_jump(
    hass: HomeAssistant, clock: FakeTime, mode: str
) -> None:
    (other,) = {*MODES} - {mode}
    light = FakeLight("a", clock, reports_after=0.05)
    await start(hass, clock, light, delivery_mode=other)

    await control(hass, MODE, mode)
    light.calls.clear()
    changed = clock.now
    await clock.passes(3)

    # As for a light that joins in: it is told everything, first its colour and then its brightness.
    first, second, third = light.calls[:3]
    # That is with the next frame. Only Readback first gives it a second for older reports.
    assert first.at - changed == pytest.approx(1 if mode == READBACK else 0.1)
    assert first.data.keys() == {"rgb_color", "transition"}
    assert (first.data["transition"], second.data) == (0, {"brightness": 255, "transition": 0.75})
    # In Send only, that is as soon as Home Assistant has taken the first one, which is at once.
    assert second.at - first.at == pytest.approx(0.05 if mode == READBACK else 0)
    assert third.at - first.at == pytest.approx(0.8)
    await stop(hass, clock)


async def test_the_command_that_is_under_way_is_waited_for_and_not_measured(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, reports_after=0.85)
    strip = await start(hass, clock, light)
    (fixture,) = strip.fixtures
    while not light.calls:
        await clock.passes(0.1)

    await control(hass, MODE, SEND_ONLY)
    answered = fixture.answered
    await clock.passes(0.7)
    assert len(light.calls) == 1  # sent in Readback, so the light owes an answer
    assert fixture.answered == answered

    await clock.passes(3)
    assert fixture.answered == answered + 1
    assert len(light.calls) > 10
    assert max(fixture.latencies) == 0  # no time of Readback is among those of Send only
    await stop(hass, clock)


async def test_back_in_readback_only_an_answer_counts_as_one(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, reports_after=0.85)
    strip = await start(hass, clock, light, delivery_mode=SEND_ONLY)
    (fixture,) = strip.fixtures
    assert fixture.answered == 0

    # The light still reports what it was told in Send only: eight states in the next second.
    await control(hass, MODE, READBACK)
    last, told = clock.now, len(light.calls)
    await clock.passes(10)

    readback = light.calls[told:]
    assert 0.9 <= readback[0].at - last <= 1.05
    assert fixture.latencies
    assert [*fixture.latencies] == pytest.approx([0.85] * len(fixture.latencies))
    reported = [command for command in readback if command.at + 0.85 <= clock.now]
    assert fixture.answered == len(fixture.latencies) == len(reported)
    await stop(hass, clock)


async def test_a_change_while_a_frame_is_drawn_lets_nothing_slip_through(
    hass: HomeAssistant, clock: FakeTime, monkeypatch: pytest.MonkeyPatch
) -> None:
    light = FakeLight("a", clock, reports_after=0.85)
    strip = await start(hass, clock, light, delivery_mode=SEND_ONLY)
    (fixture,) = strip.fixtures
    advance = Strip.advance

    def interrupted(core: Strip, elapsed_ms: float) -> Any:
        # The worker thread draws, and meanwhile the user changes the mode in the event loop.
        strip.async_set_delivery_mode(READBACK)
        return advance(core, elapsed_ms)

    monkeypatch.setattr(Strip, "advance", interrupted)
    await clock.passes(10)

    assert fixture.latencies
    assert [*fixture.latencies] == pytest.approx([0.85] * len(fixture.latencies))
    await stop(hass, clock)


async def test_a_slow_call_from_before_the_change_is_not_an_answer(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, latency=0.45)
    strip = await start(hass, clock, light, delivery_mode=SEND_ONLY)
    (fixture,) = strip.fixtures
    while not light.busy:
        await clock.passes(0.1)

    await control(hass, MODE, READBACK)
    await clock.passes(0.5)

    assert not light.busy
    assert (fixture.answered, fixture.latency) == (0, None)
    await clock.passes(5)
    assert fixture.answered == len(fixture.latencies) > 3


async def test_choosing_the_mode_that_is_on_changes_nothing(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, reports_after=0.25)
    strip = await start(hass, clock, light)
    latencies = [*strip.fixtures[0].latencies]

    await control(hass, MODE, READBACK)

    assert [*strip.fixtures[0].latencies] == latencies != []
    await clock.passes(3)
    assert gaps(light) == every(0.3, light)
    await stop(hass, clock)


# --- what the numbers mean ------------------------------------------------------------------------


async def test_the_latency_says_what_was_measured(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = [
        FakeLight("reports", clock, reports_after=0.25),
        FakeLight("answers", clock, latency=0.4),
    ]
    await start(hass, clock, *lights)
    await sensors_update(hass)

    def latency() -> tuple[str, str, list[int | None]]:
        state = hass.states.get(LATENCY)
        return (
            state.state,
            state.attributes["delivery_mode"],
            [*state.attributes["lights"].values()],
        )

    assert latency() == ("400", READBACK, [250, 400])

    # The old numbers go at once, and not with the next update of the sensors.
    await control(hass, MODE, SEND_ONLY)
    assert latency() == ("unknown", SEND_ONLY, [None, None])

    await clock.passes(5)
    await sensors_update(hass)
    assert latency() == ("400", SEND_ONLY, [0, 400])

    await control(hass, MODE, READBACK)
    assert latency() == ("unknown", READBACK, [None, None])
    await clock.passes(5)
    await sensors_update(hass)
    assert latency() == ("400", READBACK, [250, 400])
    await stop(hass, clock)


async def test_nothing_is_called_an_answer_that_nobody_waited_for(
    hass: HomeAssistant, hass_client: Any, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    lights = [FakeLight("a", clock, latency=0.05), Silent("b", clock)]
    entry = await add_strip(hass, *lights)
    await keep_fading(hass)
    found = {}
    for mode in MODES:
        await control(hass, MODE, mode)
        await clock.passes(5.09)  # when no command is under way: Home Assistant waits for those
        found[mode] = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert [report["delivery_mode"] for report in found.values()] == [*MODES]
    (prompt, silent), (prompt_later, silent_later) = (report["lights"] for report in found.values())
    assert prompt["answered"] == prompt["accepted"] == prompt["sent"] > 30
    assert (silent["answered"], silent["accepted"]) == (0, silent["sent"])
    # Send only goes on counting what was accepted, and leaves the answers alone.
    assert prompt_later["accepted"] == prompt_later["sent"] > prompt["sent"] + 30
    assert silent_later["accepted"] == silent_later["sent"] > silent["sent"] + 30
    assert [light["answered"] for light in found[SEND_ONLY]["lights"]] == [prompt["answered"], 0]


@pytest.mark.parametrize("mode", MODES)
async def test_the_self_test_judges_the_lights_by_what_the_mode_waits_for(
    hass: HomeAssistant, clock: FakeTime, mode: str
) -> None:
    lights = [FakeLight("prompt", clock, latency=0.05), Silent("silent", clock)]
    await add_strip(hass, *lights, delivery_mode=mode)
    data = {"entity_id": "light.shelf", "effects": ["Solid"], "duration": 10}

    testing = hass.async_create_task(
        hass.services.async_call("fauxled", "self_test", data, blocking=True, return_response=True)
    )
    await clock.passes(12)
    report = (await testing)["light.shelf"]

    assert report["delivery_mode"] == mode
    prompt, silent = report["lights"]
    # Solid goes from colour to colour, and only a frame where a fade begins has nothing new.
    assert prompt["accepted"] == prompt["sent"] == pytest.approx(90, abs=2)
    assert silent["accepted"] == silent["sent"]
    if mode == READBACK:
        assert (report["passed"], silent["failed_effects"]) == (False, ["Solid"])
        assert (prompt["answered"], prompt["latency_ms"]) == (prompt["sent"], 50)
        assert (silent["answered"], silent["latency_ms"]) == (0, None)
        assert silent["sent"] == pytest.approx(10, abs=1)
    else:
        assert (report["passed"], silent["failed_effects"]) == (True, [])
        assert (prompt["answered"], prompt["latency_ms"]) == (None, 50)
        assert (silent["answered"], silent["latency_ms"]) == (None, 0)
        # It never says that it has come on, so it is given a second for that.
        assert silent["sent"] == pytest.approx(85, abs=2)


async def test_a_light_that_refuses_commands_fails_the_self_test_in_send_only_too(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, error=HomeAssistantError("no route"))
    entry = await add_strip(hass, light, delivery_mode=SEND_ONLY)

    testing = hass.async_create_task(call(hass, "fauxled.self_test", effects=["Solid"]))
    await clock.passes(4)
    await testing

    report = entry.runtime_data.report
    assert report["passed"] is False
    assert (report["lights"][0]["accepted"], report["lights"][0]["failed"]) == (0, 3)


async def test_a_self_test_is_about_one_mode(hass: HomeAssistant, clock: FakeTime) -> None:
    entry = await add_strip(hass, FakeLight("a", clock))
    testing = hass.async_create_task(call(hass, "fauxled.self_test", effects=["Solid"]))
    await clock.passes(1)

    with pytest.raises(HomeAssistantError, match="already running"):
        await control(hass, MODE, SEND_ONLY)
    await control(hass, MODE, READBACK)  # which it is, so nothing changes

    await clock.passes(3)
    await testing
    assert hass.states.get(MODE).state == entry.runtime_data.report["delivery_mode"] == READBACK
    await control(hass, MODE, SEND_ONLY)
    assert hass.states.get(MODE).state == SEND_ONLY


# --- what it remembers ----------------------------------------------------------------------------


async def test_the_mode_outlives_a_restart(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock, reports_after=0.25)
    entry = await add_strip(hass, light)
    await control(hass, MODE, SEND_ONLY)
    stored = json.loads(json.dumps(dict(entry.options)))
    assert await hass.config_entries.async_remove(entry.entry_id)
    changes = async_capture_events(hass, "state_changed")

    await start(hass, clock, light, **stored)
    await clock.passes(3)

    assert gaps(light) == every(0.1, light)
    # At no moment did the list or the strip say something else.
    states = [e.data["new_state"] for e in changes if e.data["new_state"] is not None]
    assert {state.state for state in states if state.entity_id == MODE} == {SEND_ONLY}
    shown = {s.attributes["delivery_mode"] for s in states if s.entity_id == "light.shelf"}
    assert shown == {SEND_ONLY}
    await stop(hass, clock)


async def test_the_mode_outlives_a_reload(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock, reports_after=0.25)
    strip = await start(hass, clock, light)
    await control(hass, MODE, SEND_ONLY)

    assert await hass.config_entries.async_reload("shelf")
    # A light cannot do this by itself, because it takes longer than ten seconds.
    await call(hass, "light.turn_on", rgb_color=(255, 0, 255), transition=11)
    await clock.passes(3)
    light.calls.clear()
    await clock.passes(3)

    assert hass.config_entries.async_get_entry("shelf").runtime_data is not strip
    assert hass.states.get(MODE).state == SEND_ONLY
    assert gaps(light) == every(0.1, light)
    await stop(hass, clock)
