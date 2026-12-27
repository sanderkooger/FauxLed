"""The scheduling rule: who is told what and when, with lamps that answer quickly, late or never."""

import re
from bisect import bisect_left
from collections import Counter
from dataclasses import replace
from itertools import pairwise, product
from math import dist, inf
from pathlib import Path
from statistics import mean

import pytest
from bulbs import (
    LENGTHS,
    MANNERS,
    RUNNING,
    STAIRS,
    STRIPS,
    TURNS,
    Bulb,
    Event,
    Rig,
    rig,
    stalling,
    steady,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from fauxled.color import BLACK, RGB, mix, rgb_to_oklab
from fauxled.native import BUDGET, DIRECTIONS, Course, Motion, NativeSpec, seen
from fauxled.natives import NATIVES
from fauxled.palette import Meta
from fauxled.planner import OVERLAP, SOFT, Fade, Lamp, Planner, aim

PACES = (0.1, 0.3, 1.0, 4.0)
RUNNER, HANDOVER, SPREAD = (NATIVES[f"FAUXLED_{name}"] for name in ("RUNNER", "HANDOVER", "SPREAD"))
BY_CHANCE = ("Weather", "Embers", "Aurora (native)", "Aurora 2 (native)")
RED, BLUE = RGB(255, 0, 0), RGB(0, 0, 255)
NAMES = {"ids": lambda spec: spec.name}


def course(
    spec: NativeSpec = STAIRS,
    length: int = 5,
    seconds: float = 4.0,
    direction: str = "forward",
    **others: float,
) -> Course:
    return Course(spec, motion=Motion(seconds, direction), length=length, **others)


def started(on: Course, seconds: float | None = None, **others: object) -> Rig:
    """Return a strip that has been on for so long that every lamp is on the path.

    Without a time, that is no moment at which a knot is due.
    """
    strip = rig(on, **others)
    strip.run(on.fade + 2.05 if seconds is None else seconds)
    return strip


def of(lamp: int, events: list[Event]) -> list[Event]:
    return [event for event in events if event.lamp == lamp]


def phases(events: list[Event], strip: Rig) -> list[tuple[float, float]]:
    """Return at which phase each command was sent, and at which one the lamp has to be there."""
    pace = strip.planner.course.seconds_per_spot
    return [(event.departure / pace, event.arrival / pace) for event in events]


# --- one command for every knot -------------------------------------------------------------------


def ways(spec: NativeSpec) -> list[tuple[float, str]]:
    """Return every pace, and every direction at the usual one."""
    return [(4.0, way) for way in spec.directions or DIRECTIONS[:1]] + [
        (seconds, "forward") for seconds in PACES if seconds != 4.0
    ]


@pytest.mark.parametrize(("spec", "length"), STRIPS, ids=lambda it: getattr(it, "name", it))
def test_every_fade_begins_at_a_knot_and_ends_at_the_next_one(
    spec: NativeSpec, length: int
) -> None:
    for seconds, direction in ways(spec):
        on = course(spec, length, seconds, direction)
        strip = rig(on) if spec.once else started(on, 1.5 * on.fade + 2.05)

        events = strip.run(min(1.5 * on.round * on.seconds_per_spot, 40 * on.fade))

        assert events
        last: dict[int, Event] = {}
        for event in events:
            begin = event.departure / on.seconds_per_spot
            # What is due within a millisecond is due now.
            edge = on.edge(event.lamp, begin + 0.0011 / on.seconds_per_spot)
            if spec.once and edge.start * on.seconds_per_spot < SOFT + 0.6:
                continue  # it has only just come to the path
            assert edge.start * on.seconds_per_spot == pytest.approx(event.departure, abs=0.0011)
            assert event.arrival == pytest.approx(edge.end * on.seconds_per_spot, abs=0.0011)
            assert event.target == edge.target != edge.origin
            # No fade is too short for a lamp, and none leaves it on its own for more than a minute.
            assert on.shortest - 1e-6 <= event.fade.seconds <= 60 + 1e-6
            assert event.fade.transition == round(event.fade.seconds + OVERLAP, 1)
            assert not event.fade.late
            # It arrives and leaves at the same moment, or rests in the same colour meanwhile.
            if event.lamp in last:
                before = last[event.lamp]
                assert before.arrival <= event.departure + 0.0011
                assert before.target == edge.origin
                if spec is RUNNER and direction != "back_and_forth":
                    assert before.arrival == pytest.approx(event.departure)
            last[event.lamp] = event


@pytest.mark.parametrize(("spec", "length"), STRIPS, ids=lambda it: getattr(it, "name", it))
def test_the_commands_are_as_many_as_the_effect_declares(spec: NativeSpec, length: int) -> None:
    for seconds, direction in ways(spec):
        if direction == "back_and_forth":
            continue  # it has fewer there; the test after this one is about that
        on = course(spec, length, seconds, direction)
        assert on.load <= BUDGET + 1e-6
        if spec.once:
            strip, waves = rig(on), 1
            strip.run(0.8)  # until all lamps are there
        else:
            strip, waves = started(on), max(1, round(400 / length / on.fades))
        wave = on.period * on.seconds_per_spot

        events = strip.run(waves * wave - 1e-6)

        told, declared = len(events) / (waves * wave), on.load
        if spec.name in BY_CHANCE:
            # Two colours in a row can be the same by chance. In Embers, a round that has only begun
            # may have its ember already, or not yet.
            slack = 2 * length / (waves * wave) if spec.name == "Embers" else 0
            assert 0.9 * declared - slack <= told <= declared + slack + 1e-6
        elif spec.once:  # a lamp that begins its sunrise at once has its first command already
            assert declared * (1 - 1 / on.fades) - 1e-6 <= told <= declared + 1e-6
        else:
            assert told == pytest.approx(declared)
        # Nor are there many more for a while: ten seconds have room for one command to every lamp.
        assert _most(events, 10) <= 10 * BUDGET + length


def _most(events: list[Event], seconds: float) -> int:
    """Return how many commands there are at most within so many seconds."""
    times = [event.departure for event in events]
    return max(bisect_left(times, time + seconds - 1e-6) - i for i, time in enumerate(times))


@pytest.mark.parametrize("length", LENGTHS)
def test_back_and_forth_there_are_no_more_commands(length: int) -> None:
    for spec, seconds in product(RUNNING, (0.3, 4.0)):
        if "back_and_forth" not in spec.directions:
            continue
        on = course(spec, length, seconds, "back_and_forth")
        strip, there_and_back = started(on), on.round * on.seconds_per_spot

        events = strip.run(3 * there_and_back - 1e-6)

        # A way takes as long as a wave, or no longer than a light needs to the other end.
        declared = on.load * on.period / on.turn
        assert len(events) / (3 * there_and_back) <= declared + 1e-6
        assert _most(events, 10) <= 10 * BUDGET + length
        # Every lamp has its turn on the way there and on the way back. Near both ends, where these
        # are one, it still has one of them.
        assert min(Counter(event.lamp for event in events).values()) >= 3 * min(2, on.fades)


@pytest.mark.parametrize("length", LENGTHS)
@pytest.mark.parametrize("seconds", PACES)
def test_the_next_lamp_is_told_the_same_one_spot_later(length: int, seconds: float) -> None:
    on = course(RUNNER, length, seconds)
    events = started(on, 3.05).run(3 * on.period * seconds)

    for lamp in range(length - 1):
        one, other = of(lamp, events), of(lamp + 1, events)
        # The first of the other may still belong to a fade that began before.
        other = [event for event in other if event.departure >= one[0].departure + seconds - 1e-6]
        for early, late in zip(one, other, strict=False):
            assert late.target == early.target
            assert late.departure == pytest.approx(early.departure + seconds)
            assert late.arrival == pytest.approx(early.arrival + seconds)


def test_the_bulbs_show_the_path() -> None:
    # What the transition is too long is all that keeps them from it: 0.2 s in 4.2.
    on = course(HANDOVER, 5)
    strip = started(on)

    for _ in range(80):
        strip.run(0.31)
        for bulb, wanted in zip(strip.bulbs, strip.planner.colors, strict=True):
            shown = bulb.color(strip.now)
            assert max(abs(a - b) for a, b in zip(shown, wanted, strict=True)) <= 16


def test_a_still_effect_tells_every_lamp_once() -> None:
    on = course(SPREAD, 10)
    strip = rig(on)

    events = strip.run(1000)

    assert [event.lamp for event in events] == [*range(10)]
    assert {event.fade.seconds for event in events} == {SOFT}
    assert [event.target for event in events] == [*strip.planner.colors]
    assert strip.planner.wake == float("inf")
    assert strip.wakes <= 3  # so nothing has to be computed either, once the lamps are there


# --- coming to the path ---------------------------------------------------------------------------


def test_a_lamp_that_joins_in_first_comes_to_the_path_and_then_follows_it() -> None:
    on = course(STAIRS, 5, 4)
    strip = rig(on, phase=0.5, busy=steady(0.3))

    events = strip.run(6)

    first, second, third, _ = of(0, events)
    # The next knot is only due in two seconds, so it goes to a place on the edge meanwhile.
    assert first.departure == 0
    assert first.fade.seconds == SOFT
    place = 0.5 + SOFT / 4
    assert first.target == on.edge(0, place).at(place)
    assert (second.departure, second.arrival) == pytest.approx((SOFT, 2))
    assert second.target == on.edge(0, 0).target
    assert (third.departure, third.arrival) == pytest.approx((2, 6))


def test_a_lamp_goes_straight_to_a_knot_that_is_close() -> None:
    strip = rig(course(STAIRS, 5, 4), phase=0.7, busy=steady(0.3))  # 1.2 s before the knot

    first, second = of(0, strip.run(5))

    assert (first.departure, first.arrival) == pytest.approx((0, 1.2))
    assert (second.departure, second.arrival) == pytest.approx((1.2, 5.2))


@pytest.mark.parametrize("seconds", [0.1, 1, 4, 60])
def test_nobody_waits_long_for_the_light_at_first(seconds: float) -> None:
    for spec in (*NATIVES.values(), STAIRS):
        events = rig(course(spec, seconds=seconds)).run(1)
        for lamp in range(5):
            first = of(lamp, events)[0]
            assert first.departure == 0
            assert first.fade.seconds <= SOFT + 0.6


@pytest.mark.parametrize("phase", [0.0, 0.4, 3.0, 17.9, 234.56])
@pytest.mark.parametrize("spec", RUNNING, **NAMES)
def test_it_does_not_matter_when_a_strip_begins(spec: NativeSpec, phase: float) -> None:
    # A restart, a preview and a lamp that comes back all get what a strip that never stopped gets.
    for direction in spec.directions or DIRECTIONS[:1]:
        on = course(spec, 5, 1.5, direction)
        whole = rig(on)
        whole.run(phase * 1.5 + 5)
        late = rig(on, phase=phase)
        late.run(5)
        assert late.planner.phase == pytest.approx(whole.planner.phase)

        one, other = whole.run(30), late.run(30)

        assert [(event.lamp, event.target) for event in one] == [
            (event.lamp, event.target) for event in other
        ]
        for early, event in zip(one, other, strict=True):
            begin, end = early.departure - phase * 1.5, early.arrival - phase * 1.5
            assert (event.departure, event.arrival) == pytest.approx((begin, end))


# --- lamps that answer late -----------------------------------------------------------------------


def test_a_late_lamp_skips_what_it_missed_and_rejoins() -> None:
    on = course(STAIRS, 5, 4)
    strip = started(on, 6)
    strip.busy = lambda lamp, now: 6.0 if lamp == 2 and now == 8 else 0.3

    told = of(2, strip.run(20))

    # The command of 8 s is answered at 14 s. The knot of 12 s is gone, and that of 16 s is not.
    times = [(8, 12), (14, 16), (16, 20), (20, 24), (24, 28)]
    assert [(event.departure, event.arrival) for event in told] == times
    late = told[1].fade
    assert (late.late, late.skipped) == (True, 0)
    assert late.transition == 2.2  # it is not stretched
    assert [event.fade.late for event in told] == [False, True, False, False, False]
    assert told[1].target == on.edge(2, 3.5).target
    # The others never noticed.
    assert {
        event.departure for event in strip.events if event.lamp != 2 and event.departure > 6
    } == {
        8,
        12,
        16,
        20,
        24,
    }


def test_a_lamp_that_answers_just_before_a_knot_goes_on_to_the_one_after() -> None:
    on = course(STAIRS, 5, 4)
    strip = started(on, 6)
    strip.busy = lambda lamp, now: 7.5 if lamp == 2 and now == 8 else 0.3

    told = of(2, strip.run(20))

    # At 15.5 s, there is no time left to be somewhere at 16 s.
    times = [(8, 12), (15.5, 20), (20, 24), (24, 28)]
    assert [(event.departure, event.arrival) for event in told] == times
    assert (told[1].fade.late, told[1].fade.skipped) == (True, 1)


@pytest.mark.parametrize("busy", [1.1, 1.4, 1.9, 2.5, 4.2])
@pytest.mark.parametrize("spec", [spec for spec in RUNNING if not spec.once], **NAMES)
def test_a_lamp_that_is_too_slow_for_the_pace_still_takes_part(
    spec: NativeSpec, busy: float
) -> None:
    # The others are quick, so the knots do not move apart for its sake. It misses some of them. But
    # it must not end up at those that all have the same colour, and stand still for good.
    on = course(spec, 5, 1.0)
    strip = rig(on, busy=lambda lamp, _: busy if lamp == 2 else 0.3, slow={2: busy})
    strip.run(5)

    events = strip.run(min(8 * on.period * on.seconds_per_spot, 400))

    slow, quick = of(2, events), of(1, events)
    assert len(slow) >= 0.15 * len(quick)
    assert len({event.target for event in slow}) > 1
    for event in slow:
        # Where it goes is on the path, and it has the time to get there.
        end = on.edge(2, event.arrival / on.seconds_per_spot - 1e-6)
        assert (end.target, event.arrival) == (event.target, pytest.approx(end.end * 1.0, abs=1e-3))
        assert event.fade.seconds >= busy - 1e-6


def test_a_lamp_that_is_too_slow_begins_earlier_if_it_rests() -> None:
    # The light of a Handover needs one second to come up, and this lamp takes longer to answer.
    on = course(HANDOVER, 5, 1.0)
    strip = rig(on, busy=lambda lamp, _: 1.4 if lamp == 2 else 0.3, slow={2: 1.4})
    strip.run(5)

    events = strip.run(20)

    ups = {lamp: [e for e in of(lamp, events) if max(e.target) == 255] for lamp in (1, 2)}
    assert [round(event.arrival) for event in ups[2]] == [7, 12, 17, 22]  # like the others
    assert {round(event.fade.seconds, 3) for event in ups[1]} == {1}
    assert {round(event.fade.seconds, 3) for event in ups[2]} == {1.4 + 0.25}


def test_a_lamp_misses_nothing_while_it_rests() -> None:
    on = course(HANDOVER, 10, 1)
    strip = started(on, 9.5)
    strip.busy = lambda lamp, now: 9.2 if lamp == 0 and now == 10 else 0.3

    fall, rise = of(0, strip.run(10))

    # The light was at lamp 0 at 10 s, and comes back at 20 s. Eight knots came by in between, and
    # it had to do nothing at any of them.
    assert (fall.departure, fall.arrival) == (10, 11)
    assert (rise.departure, rise.arrival) == pytest.approx((19.2, 20))
    assert (rise.fade.late, rise.fade.skipped) == (True, 0)


def test_an_answer_that_is_in_time_changes_nothing() -> None:
    on = course(STAIRS, 5, 4)
    quick, slow = started(on, 9, busy=steady(0.0)), started(on, 9, busy=steady(3.9))

    assert [event[:5] for event in quick.run(40)] == [event[:5] for event in slow.run(40)]


def off(one: RGB, other: RGB) -> int:
    """Return the largest difference of a channel."""
    return max(abs(a - b) for a, b in zip(one, other, strict=True))


def longest(on: Course) -> float:
    """Return how many seconds the longest fade lasts that a lamp makes in a wave."""
    longest, phase = on.fade, 0.0
    while phase < on.round:
        edge = on.edge(0, phase)
        if edge.origin != edge.target:
            longest = max(longest, (edge.end - edge.start) * on.seconds_per_spot)
        phase = edge.end
    return longest


@settings(max_examples=150, deadline=None)
@given(
    spec=st.sampled_from((*RUNNING, STAIRS)),
    length=st.sampled_from(LENGTHS),
    seconds=st.sampled_from(PACES),
    direction=st.sampled_from(DIRECTIONS),
    manner=st.sampled_from(MANNERS),
    seed=st.integers(0, 1000),
)
@example(HANDOVER, 10, 0.1, "backward", TURNS, 161)
@example(STAIRS, 10, 0.3, "backward", TURNS, 722657)
@example(STAIRS, 5, 0.3, "back_and_forth", TURNS, 551445)
def test_every_lamp_is_back_on_the_path_soon_after_its_answer(
    spec: NativeSpec, length: int, seconds: float, direction: str, manner: str, seed: int
) -> None:
    length = int(min(max(length, spec.least), spec.most))
    on = course(spec, length, seconds, direction)
    strip = rig(on, busy=stalling(seed), manner=manner)

    strip.run(60.05)  # at 60, a lamp could be due that was not asked for yet

    for lamp in range(length):
        told = of(lamp, strip.events)
        for one, other in pairwise(told):
            assert other.departure >= one.answer  # one command at a time
            assert strip.now >= one.answer
        for event in told:
            # It has time enough, and is there within a busy time and a fade.
            assert 0.1 <= event.fade.seconds <= strip.usual + longest(on) + SOFT + 1e-6
            # What is due within a millisecond is due now, so it can be a little off its time.
            where, moment = event.arrival / on.seconds_per_spot, 0.0011 / on.seconds_per_spot
            moments = [max(where + moment * i, 0) for i in (-1, 0, 1)]
            wanted = [seen(on.edge(lamp, at).at(at)) for at in moments]
            assert min(off(seen(event.target), one) for one in wanted) <= 2
        # However late it was, there is no lamp that nobody thinks of any more. It rests like the
        # path does, or it was late and has the colour already with which it can be back on it.
        path = on.edge(lamp, strip.planner.phase)
        idle = strip.now - max(told[-1].answer, told[-1].arrival)
        rests = path.origin == path.target == told[-1].target
        waits = path.target == told[-1].target and idle < strip.usual + longest(on)
        assert idle < longest(on) or rests or waits


@pytest.mark.parametrize("manner", MANNERS)
def test_no_manner_of_a_bulb_makes_it_flash_or_leaves_it_behind(manner: str) -> None:
    on = course(HANDOVER, 5, 4)
    strip = rig(on, busy=stalling(3, chance=0.2), manner=manner)
    strip.run(200)

    behind = 0
    for tick in range(100, 2000):
        now = tick / 10
        for lamp, bulb in enumerate(strip.bulbs):
            before, after = bulb.color(now - 0.1), bulb.color(now)
            if manner not in ("jumps", "cuts"):  # those two do what they do
                assert abs(max(after) - max(before)) <= 60
            wanted = on.edge(lamp, now / 4).at(now / 4)
            behind += max(abs(a - b) for a, b in zip(after, wanted, strict=True)) > 60
    # A fifth of all commands takes six seconds here, which is longer than a fade.
    assert behind / (5 * 1900) < {"ignores": 0.75, "cuts": 0.75}.get(manner, 0.35)


def _visibly_off(manner: str) -> int:
    """Return for how many percent of 200 seconds the lights of a Runner are not on the path."""
    on = course(RUNNER, 5, 4)
    strip = rig(on, busy=steady(0.6), manner=manner)
    strip.run(200)

    off = []
    for now, (lamp, bulb) in product(range(10, 200), enumerate(strip.bulbs)):
        wanted = on.edge(lamp, now / 4).at(now / 4)
        off.append(dist(rgb_to_oklab(bulb.color(now)), rgb_to_oklab(wanted)) > 0.1)
    return round(100 * mean(off))


def test_the_record_says_which_bulbs_the_overlap_suits(monkeypatch: pytest.MonkeyPatch) -> None:
    path = Path(__file__).parents[1] / "docs/adr/0015-when-a-light-gets-its-next-fade.md"
    rows = re.findall(r"^\| .+ \| (\d+) % \| (\d+) % \| (\d+) % \|$", path.read_text("utf-8"), re.M)

    for column, overlap in enumerate((0.2, 0.0, -0.2)):
        monkeypatch.setattr("fauxled.planner.OVERLAP", overlap)
        assert [int(row[column]) for row in rows] == [*map(_visibly_off, MANNERS)]


def test_only_a_fade_that_begins_late_counts_as_late() -> None:
    strip = started(course(STAIRS, 5, 1), busy=steady(0.99))
    assert not any(event.fade.late for event in strip.run(30))

    strip.busy = steady(1.05)  # a few hundredths of a second do not matter
    assert not any(event.fade.late for event in strip.run(1.9))

    strip.busy = steady(1.5)
    fades = [event.fade for event in of(0, strip.run(20))][-8:]
    # After every late answer, it skips a knot, and so it is in time for the one after that.
    assert {(fade.late, fade.skipped) for fade in fades} == {(True, 1), (False, 0)}
    assert all(one.late != other.late for one, other in pairwise(fades))


# --- changes --------------------------------------------------------------------------------------


def test_a_change_of_pace_moves_no_colour_from_its_place() -> None:
    on = course(STAIRS, 5, 4)
    strip = started(on, 9.3)
    phase, colors = strip.planner.phase, strip.planner.colors

    strip.planner.follow(replace(on, motion=Motion(2)))

    assert (strip.planner.phase, strip.planner.colors) == (phase, colors)
    # Every lamp is told that it has less time for the same colour.
    events = strip.run(0)
    assert [event.lamp for event in events] == [*range(5)]
    for event in events:
        edge = on.edge(event.lamp, phase)
        assert event.target == edge.target
        assert event.fade.seconds == pytest.approx((edge.end - phase) * 2)
        assert event.fade.anew
        assert not event.fade.late


def test_a_busy_lamp_hears_of_a_change_when_it_has_answered() -> None:
    on = course(STAIRS, 5, 4)
    strip = started(on, 6)
    strip.busy = lambda lamp, _now: 1.5 if lamp == 3 else 0.0
    strip.run(2.5)  # at 8 s, all of them were told something

    strip.planner.follow(replace(on, motion=Motion(8)))
    events = strip.run(2)

    assert {event.lamp: event.departure for event in events} == pytest.approx(
        {0: 8.5, 1: 8.5, 2: 8.5, 4: 8.5, 3: 9.5}
    )
    assert {event.arrival for event in events} == {8.5 + 3.5 * 2}


def test_another_palette_shows_with_the_next_knot() -> None:
    on = course(STAIRS, 5, 4)
    strip = started(on, 6)
    blue = replace(on, settings=replace(on.settings, palette=Meta.COLOR_1, color1=BLUE))

    strip.planner.follow(blue)
    events = strip.run(1)

    assert [(event.arrival, event.target) for event in events] == [(8, BLUE)] * 5
    assert strip.run(100) == []  # all colours are the same now, so nobody is told anything


def test_a_change_that_has_to_show_at_once_does() -> None:
    on = course(STAIRS, 5, 4)
    strip = started(on, 6.5)

    strip.planner.disturb(0.3)
    events = strip.run(3)

    first, second, third = of(0, events)
    place = 7.1 / 4  # not in 0.3 s, because the lamp needs 0.6 s to answer
    assert (first.departure, first.arrival) == pytest.approx((6.5, 7.1))
    assert first.target == on.edge(0, place).at(place)
    assert (second.departure, second.arrival) == pytest.approx((7.1, 8))
    assert (third.departure, third.arrival) == pytest.approx((8, 12))


def test_the_level_of_the_strip_is_that_of_the_moment_when_a_fade_ends() -> None:
    on = course(STAIRS, 5, 1)
    planner = Planner(on)
    planner.disturb(5)  # the strip gets darker for five seconds
    lamps = [Lamp()] * 5

    levels = []
    for second in range(8):
        fades = planner.plan(lamps, lambda ahead, now=second: 1 - min(now + ahead, 5) / 10)
        levels.append(fades[0].level if fades[0] else None)
        planner.let_pass(1)

    assert levels == pytest.approx([0.9, 0.8, 0.7, 0.6, 0.5, 0.5, 0.5, 0.5])


def test_a_level_that_changes_on_a_long_fade_is_there_in_time() -> None:
    planner = Planner(course(STAIRS, 1, 60))
    planner.plan([Lamp()])
    planner.let_pass(10)
    planner.plan([Lamp()])

    planner.disturb(2)
    (fade,) = planner.plan([Lamp()], lambda ahead: 1 - min(ahead, 2) / 4)

    assert fade is not None
    assert (fade.seconds, fade.level) == pytest.approx((2, 0.5))
    planner.let_pass(2)
    (fade,) = planner.plan([Lamp()], lambda _: 0.5)
    assert fade is not None
    assert (fade.seconds, fade.level) == pytest.approx((48, 0.5))


def test_a_change_that_takes_longer_than_a_fade_is_over_in_time() -> None:
    planner = Planner(course(STAIRS, 1, 4))
    planner.disturb(5)  # the strip comes up from dark for five seconds

    told, now = [], 0.0
    for _ in range(4):
        (fade,) = planner.plan([Lamp()], lambda ahead, now=now: min(now + ahead, 5) / 5)
        assert fade is not None
        told.append((now, now + fade.seconds, fade.level))
        now += planner.wake
        planner.let_pass(planner.wake)

    # The second knot is at 8 s. By then it would have taken three seconds too long.
    assert told == [(0, 4, 0.8), (4, 5, 1), (5, 8, 1), (8, 12, 1)]


def test_a_lamp_at_rest_hears_of_another_level_at_once() -> None:
    planner = Planner(course(SPREAD, 1))
    planner.plan([Lamp()])
    planner.let_pass(10)

    planner.disturb(2)
    (fade,) = planner.plan([Lamp()], lambda _: 0.5)

    assert fade is not None
    assert (fade.seconds, fade.level) == (2, 0.5)


def test_a_lamp_on_a_long_fade_can_be_told_to_hurry() -> None:
    planner = Planner(course(SPREAD, 1))
    planner.disturb(60)
    (slow,) = planner.plan([Lamp()])
    planner.let_pass(10)

    planner.disturb(SOFT)
    (quick,) = planner.plan([Lamp()])

    assert slow is not None
    assert quick is not None
    assert (slow.seconds, quick.seconds) == (60, SOFT)
    assert quick.target == slow.target
    assert quick.anew  # it must not be left out because the colour is the same


def test_a_lamp_that_is_right_already_is_told_nothing() -> None:
    # They are on their way to the next knot, and will be in time.
    strip = started(course(STAIRS, 5, 4), 6)
    strip.planner.disturb()
    assert strip.run(1) == []

    # They have the only colour that there is, however often the pace changes.
    plain = course(STAIRS, 5, 4)
    plain = replace(plain, settings=replace(plain.settings, palette=Meta.COLOR_1))
    strip = started(plain, 9)
    for seconds in (2, 7, 3):
        strip.planner.follow(replace(plain, motion=Motion(seconds)))
        assert strip.run(0.3) == []


def test_a_lamp_that_was_late_may_have_the_colour_of_its_next_knot_already() -> None:
    three = replace(STAIRS, knots=3, fades=3)
    on = course(three, 1, 1, shortest=4)  # three colours, with four seconds in between
    strip = rig(on, busy=lambda _lamp, now: 13 if 3.9 < now < 4.1 else 0.1)
    strip.run(16.9)
    assert [round(event.departure, 2) for event in strip.events] == [0, 0.75, 4]

    # It answers at 17 s, with the colour of 8 s, and that comes again at 20 s. Until then it needs
    # nothing, however often the pace changes and that moment with it.
    assert strip.run(0.5) == []
    for seconds in (3, 2.5):
        strip.planner.follow(replace(on, motion=Motion(seconds)))
        assert strip.run(0.2) == []
    assert strip.run(6)[0].target != strip.events[2].target


def test_a_lamp_that_was_at_rest_makes_its_next_fade_in_one_go() -> None:
    strip = started(course(HANDOVER, 5, 4), 1)
    strip.planner.disturb(SOFT)

    # Nothing has changed for lamp 3, which waits until the light comes from lamp 2 at 8 s.
    assert [(event.departure, event.arrival) for event in of(3, strip.run(10))] == [(8, 12)]


def test_what_cannot_be_faded_over_is_a_jump() -> None:
    # A lamp that goes from its white LEDs to its coloured ones (S4).
    on = course(STAIRS, 1, 4)
    planner = Planner(on, 0.5)
    planner.plan([Lamp()])
    planner.disturb(0.75, cut=True)
    planner.disturb(0.75)  # and the brightness changes too, before the lamp is told

    (jump,) = planner.plan([Lamp(busy=0.4)])

    assert jump == Fade(planner.colors[0], 1.0, 0.0)
    assert jump.transition == 0
    assert planner.wake == pytest.approx(0.4)
    planner.let_pass(0.4)
    (fade,) = planner.plan([Lamp()])
    assert fade is not None
    assert fade.seconds == pytest.approx(1.6)


# --- the limits follow the lamps ------------------------------------------------------------------


def test_the_knots_move_apart_as_soon_as_the_lamps_are_slower() -> None:
    planner = Planner(course(STAIRS, 5, 1))
    planner.let_pass(7)
    assert planner.course.spots == 1

    planner.measure(2.5)

    assert (planner.course.spots, planner.course.fade) == (3, 3)
    assert planner.phase / planner.course.period == pytest.approx(7 / 5)
    assert planner.plan([Lamp()] * 5).count(None) == 0  # every lamp has another aim now


def test_the_knots_do_not_go_to_and_fro() -> None:
    planner = Planner(course(STAIRS, 5, 1))
    planner.measure(2.5)

    spots = []
    for shortest in (1.9, 1.7, 1.9, 1.5, 1.9, 2.1, 0.9, 0.7):
        planner.measure(shortest)
        spots.append(planner.course.spots)

    # Two spots would do for 1.9 s, but only just.
    assert spots == [3, 3, 3, 2, 2, 3, 2, 1]


def test_a_still_effect_does_not_care_how_quick_the_lamps_are() -> None:
    planner = Planner(course(SPREAD, 3, 0.1))
    planner.plan([Lamp()] * 3)
    planner.let_pass(0.3)  # so they are still on their way

    planner.measure(9)

    assert planner.plan([Lamp()] * 3) == (None,) * 3


# --- all kinds of lamps ---------------------------------------------------------------------------


def test_a_lamp_that_cannot_fade_jumps_from_knot_to_knot() -> None:
    on = course(HANDOVER, 5, 4)
    planner = Planner(on, 0.5)
    lamps = [Lamp(fades=False, busy=0.0)] * 5

    told: list[tuple[float, int, RGB]] = []
    for _ in range(9):
        for lamp, fade in enumerate(planner.plan(lamps)):
            if fade is not None:
                assert (fade.seconds, fade.transition) == (0, 0)
                told.append((planner.phase, lamp, fade.target))
        planner.let_pass(planner.wake)

    light, dark = HANDOVER.edge(on, 0, 0).origin, HANDOVER.edge(on, 0, 0).target
    # The light is always at one lamp, at the moment when the others would reach that knot.
    assert told[:5] == [(0.5, 0, light), *((0.5, lamp, dark) for lamp in (1, 2, 3, 4))]
    assert told[5:11] == [
        (phase, lamp, light if lamp == phase else dark)
        for phase in (1, 2, 3)
        for lamp in (phase - 1, phase)
    ]


def test_a_lamp_that_cannot_fade_has_the_last_level_at_once() -> None:
    planner = Planner(course(SPREAD, 1))

    (jump,) = planner.plan([Lamp(fades=False)], lambda ahead: min(ahead, 5) / 5)

    assert jump is not None
    assert jump.level == 1


def test_a_lamp_that_was_gone_comes_back_to_the_path() -> None:
    on = course(STAIRS, 3, 4)
    planner = Planner(on)
    planner.plan([Lamp()] * 3)
    planner.let_pass(10)

    assert planner.plan([Lamp(), None, Lamp()])[1] is None
    planner.let_pass(1)
    fades = planner.plan([Lamp(), Lamp(join=SOFT), Lamp()])

    # Nobody else hears of it, and it is not blamed for what it has missed.
    assert [fade is None for fade in fades] == [True, False, True]
    fade = fades[1]
    assert fade is not None
    assert (fade.late, fade.skipped, fade.seconds) == (False, 0, 1)
    assert fade.target == on.edge(1, 11 / 4).target


def test_a_lamp_that_was_gone_may_show_anything() -> None:
    planner = Planner(course(SPREAD, 2))
    planner.plan([Lamp()] * 2)
    planner.let_pass(5)
    planner.plan([None, Lamp()])
    planner.let_pass(5)

    back, other = planner.plan([Lamp()] * 2)

    assert back is not None
    assert back.anew
    assert other is None


def test_a_lamp_without_an_adjustable_white_is_left_out_of_an_effect_of_whites() -> None:
    # A colour that only looks like that white would be something else than what was asked for.
    lamps = [Lamp(), Lamp(white=False), None]

    for name, told in (("TIDE", [True, False, False]), ("DUET", [True, True, False])):
        planner = Planner(course(NATIVES[f"FAUXLED_{name}"], 3))
        assert [fade is not None for fade in planner.plan(lamps)] == told
        planner.let_pass(planner.wake)
        assert [fade is not None for fade in planner.plan(lamps)] == told
        # If it turns out that it has one after all, it comes to the path like any other lamp.
        fade = planner.plan([Lamp(), Lamp(), None])[1]
        if name == "TIDE":
            assert fade is not None
            assert (fade.anew, fade.seconds) == (True, SOFT)


def test_a_lamp_that_joins_in_takes_as_long_as_the_strip() -> None:
    planner = Planner(course(SPREAD, 1))
    planner.disturb(5)  # it is being switched on with this transition

    (fade,) = planner.plan([Lamp(join=0.1)])

    assert fade is not None
    assert fade.seconds == 5


def test_a_lamp_that_lost_a_command_is_told_again() -> None:
    planner = Planner(course(SPREAD, 1))
    (first,) = planner.plan([Lamp()])
    planner.let_pass(0.2)
    assert planner.plan([Lamp()]) == (None,)

    (again,) = planner.plan([Lamp(join=SOFT)])

    assert first is not None
    assert again is not None
    assert again.target == first.target


def test_a_busy_lamp_is_left_alone() -> None:
    planner = Planner(course(STAIRS, 2))

    assert [fade is None for fade in planner.plan([Lamp(free=False), Lamp()])] == [True, False]
    planner.let_pass(100)
    assert planner.plan([Lamp(free=False), Lamp(free=False)]) == (None, None)
    assert planner.wake == float("inf")  # their answers are what counts now


def test_a_lamp_that_is_still_busy_at_its_knot_wakes_nobody_again_and_again() -> None:
    planner = Planner(course(STAIRS, 1, 4), 0.9)
    planner.plan([Lamp()])
    planner.let_pass(planner.wake - 1e-12)  # sums of seconds are never quite exact

    assert planner.plan([Lamp(free=False)]) == (None,)
    assert planner.wake >= 0.001  # less than that would not move every clock
    planner.let_pass(planner.wake)
    assert planner.wake == float("inf")


# --- the rule by itself ---------------------------------------------------------------------------


@pytest.mark.parametrize("spec", RUNNING, **NAMES)
@pytest.mark.parametrize("busy", [0.0, 0.6, 2.0, 6.0])
def test_the_aim_is_the_first_knot_that_is_a_busy_time_ahead(spec: NativeSpec, busy: float) -> None:
    for direction, seconds in product(DIRECTIONS, PACES):
        on = course(spec, 5, seconds, direction)
        for lamp, step in product(range(5), range(60)):
            phase = step * 0.37
            target, there = aim(on, lamp, phase, busy)

            lead = max(busy, 0.1) / on.seconds_per_spot
            assert there >= phase + lead - 1e-6
            if on.edge(lamp, phase + lead).end == inf:
                continue  # nothing comes any more
            # There is no other knot in between.
            assert on.edge(lamp, there - 1e-6).start <= phase + lead + 1e-6
            assert on.edge(lamp, there - 1e-6).target == target
            assert on.edge(lamp, there).origin == target


@pytest.mark.parametrize("seconds", [0.04, 0.8, 1.23, 4, 59.99])
def test_the_transition_overlaps_with_the_next_fade_in_whole_steps(seconds: float) -> None:
    transition = Fade(RED, 1.0, seconds).transition

    assert transition == round(transition, 1)
    assert OVERLAP - 0.05 <= transition - seconds + 1e-9 <= OVERLAP + 0.05 + 1e-9


def test_the_simulated_bulbs_do_what_they_are_said_to_do() -> None:
    shown = {}
    for manner in MANNERS:
        bulb = Bulb(manner)
        bulb.told(0, RED, 2)
        bulb.told(1, BLUE, 1)
        shown[manner] = tuple(bulb.color(at / 10) for at in range(10, 31, 5))

    half = mix(BLACK, RED, 0.5)
    assert shown[TURNS] == (half, mix(half, BLUE, 0.5), BLUE, BLUE, BLUE)
    assert shown["jumps"] == (RED, mix(RED, BLUE, 0.5), BLUE, BLUE, BLUE)
    assert shown["finishes"] == (half, mix(BLACK, RED, 0.75), RED, mix(RED, BLUE, 0.5), BLUE)
    assert shown["ignores"] == (half, mix(BLACK, RED, 0.75), RED, RED, RED)
    assert shown["cuts"] == (BLUE,) * 5
