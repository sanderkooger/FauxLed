"""The planner: what a lamp is told that is late, slow, gone or changed (docs/adr/0025).

What it does as long as all is well is in test_ticks.py. All of this is what a lamp gets at the
other end of the engine, too.
"""

from dataclasses import replace
from itertools import pairwise

import pytest
from backends import STEPPER, House, house

from fauxled.color import RGB, rgb_to_hsv
from fauxled.driver import Command
from fauxled.natives import NATIVES
from fauxled.palette import Meta
from fauxled.planner import SOFT

RED, YELLOW, GREEN = RGB(255, 0, 0), RGB(255, 255, 0), RGB(0, 255, 0)
ORANGE = RGB(255, 128, 0)
EFFECTS = pytest.mark.parametrize("effect", [spec.name for spec in NATIVES.values()])


def times(show: House, lamp: int, begin: float = 0) -> list[tuple[float, float | None]]:
    """Return when a lamp was told something from a moment on, and for how long it fades."""
    log = show.drivers[lamp].log
    return [(round(at, 2), command.transition) for at, command in log if at >= begin - 1e-6]


def hue(show: House, lamp: int, at: float) -> float:
    """Return which hue a lamp shows at a moment."""
    look = show.drivers[lamp].shows(at)
    assert look is not None
    return rgb_to_hsv(look.color).hue


def off(one: float, other: float) -> float:
    """Return how far apart two hues are, in degrees."""
    return abs((one - other + 180) % 360 - 180)


def right(show: House, lamp: int, at: float) -> bool:
    """Whether a lamp shows at a moment of Runner Wave what it would show if it never was late."""
    return off(hue(show, lamp, at), 60 * (at - lamp - 1)) < 1.5


def on_the_path(show: House, lamp: int) -> bool:
    """Whether a lamp shows right now what the effect wants to show at this moment."""
    look = show.drivers[lamp].shows(show.clock.now)
    assert look is not None
    wanted = show.planner.colors[lamp]
    return max(abs(a - b) for a, b in zip(look.shown, wanted, strict=True)) <= 3


# --- what the lamps make of it --------------------------------------------------------------------


@pytest.mark.parametrize("lamp", [0, 4])
def test_the_hue_of_a_lamp_turns_evenly(lamp: int) -> None:
    # Sixty degrees a second, without a rest or a jump: that is what was seen on real bulbs.
    show = house("Runner Wave", busy=0.6)
    show.run(30)

    moments = [lamp + 1 + step / 20 for step in range(500)]

    assert all(right(show, lamp, at) for at in moments)


def test_at_the_highest_intensity_a_lamp_mostly_rests() -> None:
    show = house("Runner Wave", intensity=255)
    show.run(20)

    shown = [hue(show, 0, 1 + step / 100) for step in range(1801)]

    rests = sum(one == other for one, other in pairwise(shown))
    assert rests == pytest.approx(0.7 * 1800, abs=20)


@EFFECTS
def test_the_planner_knows_what_the_lamps_show(effect: str) -> None:
    # It is for a picture of the effect, and for a change to frames, which go on from there.
    show = house(effect, seed=3)

    for _ in range(40):
        show.run(0.27)
        for driver, color in zip(show.drivers, show.planner.colors, strict=True):
            look = driver.shows(show.clock.now)
            if look is None:
                assert color == RGB(0, 0, 0)
            elif len(driver.log) > 1:  # a lamp that comes in rises from the dark in its own way
                assert max(abs(a - b) for a, b in zip(look.shown, color, strict=True)) <= 3


# --- the pace that somebody sets ------------------------------------------------------------------


def test_a_lamp_that_answers_after_the_tick_still_hears_every_tick() -> None:
    # "When set .5 i expect each light to switch color every half a second." These lamps take 0.8
    # seconds to answer, so one or two commands are always under way.
    show = house("Runner Wave", seconds_per_spot=0.5, busy=0.8)
    show.run(30)

    for lamp in range(5):
        begin = 0.5 * lamp  # when the first colour comes to it
        assert times(show, lamp) == [(begin + 0.5 * n, 0.5) for n in range(60 - lamp)]
    assert not any(cue.late or cue.skipped for _, _, cue in show.cues)


@pytest.mark.parametrize("busy", [0.0, 0.3, 0.8, 1.4])
@pytest.mark.parametrize("pace", [0.5, 0.6, 0.7, 1.0, 1.3, 2.0, 4.0])
@pytest.mark.parametrize("effect", ["Runner Wave", "Aurora (native)"])
def test_the_pace_that_is_set_is_the_pace_that_the_lamps_get(
    effect: str, pace: float, busy: float
) -> None:
    show = house(effect, seconds_per_spot=pace, busy=busy, seed=3)
    show.run(20 * pace - 0.01)

    assert show.planner.course.tick == pace
    # A lamp fades all of the tick, so it glides on and on.
    assert {transition for lamp in range(5) for _, transition in times(show, lamp)} == {pace}
    for lamp in range(5):
        ticks = [at / pace for at, _ in times(show, lamp)]
        assert ticks == pytest.approx([round(tick) for tick in ticks], abs=0.02)
        assert len({round(tick) for tick in ticks}) == len(ticks) >= 12
    assert not any(cue.late or cue.skipped for _, _, cue in show.cues)


@pytest.mark.parametrize("length", [1, 5, 20, 50])
def test_the_pace_does_not_depend_on_how_many_lamps_there_are(length: int) -> None:
    show = house("Runner Wave", length=length, seconds_per_spot=0.5, busy=0.8)
    show.strip.fill()
    show.run(9.99)

    assert show.planner.course.tick == 0.5
    assert all(len(driver.log) == 20 for driver in show.drivers)


# --- lamps that answer nothing any more -----------------------------------------------------------


def stalled(seconds: float) -> House:
    """Return a strip on which the lamp 2 answered nothing for so long, from the tick 10 on."""
    show = house("Runner Wave", busy=0.6)
    show.run(9.9)
    show.drivers[2].mute = 10 + seconds
    show.run(14.1)
    return show


@pytest.mark.parametrize("seconds", [1.4, 2.5, 2.9])
def test_who_answers_late_is_told_everything_in_time(seconds: float) -> None:
    show = stalled(seconds)

    assert times(show, 2, 9) == [(at, 1.0) for at in range(9, 24)]
    assert all(right(show, 2, 10 + step / 10) for step in range(140))
    assert not any(cue.late for _, _, cue in show.cues)


def test_a_silent_lamp_is_left_alone_until_it_answers() -> None:
    show = stalled(3.4)

    # After three commands without an answer, nobody tells it more. When it is back, it takes what
    # is left of the tick that is on, and is where it has to be when the next one begins.
    assert times(show, 2, 10)[:6] == [
        *((at, 1.0) for at in (10, 11, 12)),
        (13.4, 0.6),
        (14, 1.0),
        (15, 1.0),
    ]
    assert all(right(show, 2, 14 + step / 10) for step in range(90))
    late = [(round(at, 2), lamp, cue.skipped) for at, lamp, cue in show.cues if cue.late]
    assert late == [(13.4, 2, 0)]


@pytest.mark.parametrize(
    ("seconds", "then", "skipped"),
    [
        (3.05, (13.05, 1.0), 0),  # nobody would call this late,
        (3.65, (13.65, 0.3), 0),  # and this is the shortest fade
        (3.75, (14, 1.0), 1),  # Here is no time for a fade, so it takes part again in the next tick
        (4.5, (14.5, 0.5), 1),
        (7.2, (17.2, 0.8), 4),
    ],
)
def test_nothing_that_a_silent_lamp_has_missed_is_made_up_for(
    seconds: float, then: tuple[float, float], skipped: int
) -> None:
    show = stalled(seconds)

    assert times(show, 2, 12.5)[0] == then
    begin = int(then[0])
    assert times(show, 2, begin + 1)[:3] == [(begin + 1 + n, 1.0) for n in range(3)]
    assert next(cue.skipped for at, lamp, cue in show.cues if lamp == 2 and at > 12.5) == skipped
    assert sum(cue.late for _, _, cue in show.cues) == (seconds > 3.1)


def test_no_other_lamp_waits_for_a_silent_one() -> None:
    show, well = stalled(8.2), stalled(0.6)

    for lamp in (0, 1, 3, 4):
        assert times(show, lamp) == times(well, lamp)
        assert show.drivers[lamp].log == well.drivers[lamp].log


def test_an_answer_is_no_reason_to_look_after_the_lamps() -> None:
    # Otherwise there would be a round for each of them, in which nobody needs anything.
    well, silent = stalled(0.6), stalled(8.0)

    assert well.rounds <= 24 + 2
    assert silent.rounds <= 24 + 2 + 3  # three answers come when they were given up on


def test_a_tick_that_is_about_to_begin_is_no_reason_to_hurry() -> None:
    # Nobody can sleep for a ten millionth of a second, so that would be a loop without a pause.
    show = house("Runner Wave")
    show.run(5.5)

    show.planner.let_pass(0.5 - 1e-7)

    assert show.planner.wake == 0.001


@pytest.mark.parametrize("seed", range(4))
@EFFECTS
def test_a_lamp_that_stalls_by_chance_is_back_soon(effect: str, seed: int) -> None:
    show = house(effect, busy=0.4, seed=seed)
    for step in range(150):
        for lamp, driver in enumerate(show.drivers):
            if (step * 7 + lamp * 3 + seed) % 31 == 0:
                driver.mute = show.clock.now + 5.3
        show.run(0.4)
    assert any(cue.skipped for _, _, cue in show.cues) or effect == "Candle"
    show.run(6)

    # Two ticks later, all lamps are where they belong again.
    course = show.planner.course
    show.run((3 - show.planner.phase % 1) * course.tick - 0.01)
    tick = int(show.planner.phase)
    for lamp, driver in enumerate(show.drivers):
        look, wanted = driver.shows(show.clock.now), course.look(lamp, tick)
        assert look is not None
        assert wanted is not None
        assert max(abs(a - b) for a, b in zip(look.shown, wanted.shown, strict=True)) <= 6


# --- changes by the user --------------------------------------------------------------------------


def another(show: House, stop: float = SOFT, **settings: RGB | int) -> None:
    """Change what the strip looks like, as somebody does who takes another palette."""
    course = show.planner.course
    show.planner.follow(replace(course, settings=replace(course.settings, **settings)), stop)


def test_a_change_shows_with_the_next_tick() -> None:
    show = house("Runner Wave", busy=0.2)
    show.run(10.5)

    another(show, palette=Meta.COLOR_1, color1=ORANGE)
    show.run(5)

    # Nobody gets a second command in the tick that has begun, and everybody fades over in the next.
    for lamp, driver in enumerate(show.drivers):
        assert times(show, lamp, 10) == [(10, 1.0), (11, 1.0)]
        assert driver.log[-1].command.color == ORANGE


def test_who_was_not_told_anything_in_a_tick_does_not_wait_for_the_next_one() -> None:
    # All lamps have the only colour of this palette already, so they are left alone.
    show = house("Runner Wave", palette=Meta.COLOR_1, color1=GREEN)
    show.run(10.5)
    assert all(times(show, lamp, 5) == [] for lamp in range(5))

    another(show, color1=ORANGE)
    show.run(3)

    # This is their first command in the tick 10, and half of that is left.
    assert all(times(show, lamp, 5) == [(10.5, 0.5)] for lamp in range(5))


@pytest.mark.parametrize(("left", "then"), [(1.4, (16, 4.0)), (1.6, (14.4, 0.7))])
def test_a_change_waits_for_a_second_and_a_half_at_most(
    left: float, then: tuple[float, float]
) -> None:
    show = house("Runner Wave", seconds_per_spot=4.0)
    show.strip.fill()
    show.run(16 - left)

    another(show, palette=Meta.COLOR_1, color1=ORANGE)
    show.run(5)

    assert all(times(show, lamp, 12.1) == [then] for lamp in range(5))


def test_nobody_waits_long_for_a_change() -> None:
    show = house("Runner Wave", seconds_per_spot=30.0)
    show.strip.fill()
    show.run(62)

    another(show, palette=Meta.COLOR_1, color1=GREEN)
    show.run(20)

    # The next tick is far away, so this is the one time that a lamp hears twice of the same tick.
    for lamp in range(5):
        assert times(show, lamp, 61) == [(62, 0.7)]
        assert hue(show, lamp, 62.75) == 120


@pytest.mark.parametrize("moment", [62, 69.5, 78.4])
def test_who_changes_something_again_and_again_does_not_wait_either(moment: float) -> None:
    # A tick of 30 seconds is told in parts of 10. When the next part begins is of no interest.
    show = house("Runner Wave", seconds_per_spot=30.0, busy=0.4)
    show.strip.fill()
    show.run(moment)

    for color in (RED, YELLOW, GREEN, ORANGE):  # as with a slider
        another(show, palette=Meta.COLOR_1, color1=color)
        show.run(0.2)
    show.run(1.5)

    for lamp, driver in enumerate(show.drivers):
        assert hue(show, lamp, moment + 2) == pytest.approx(30, abs=0.5)
        assert len([sent for sent in driver.log if sent.at >= moment - 1e-6]) <= 4


def test_a_change_can_take_as_long_as_somebody_wants() -> None:
    show = house("Runner Wave", seconds_per_spot=30.0)
    show.strip.fill()
    show.run(62)

    another(show, 8.0, color1=GREEN, color2=RED, palette=Meta.COLORS_1_AND_2)
    show.run(27.9)

    # In 8 seconds, a lamp comes to where it would be by then, and it goes on from there.
    course, tick = show.planner.course, int(show.planner.phase)
    for lamp in range(5):
        (at, soon), *rest = times(show, lamp, 61)
        assert (at, soon) == (62, 8.0)
        assert [transition for _, transition in rest] == [10.0, 10.0]
        assert [at for at, _ in rest] == [70, 80]
        end = course.look(lamp, tick)
        assert end is not None
        assert off(hue(show, lamp, show.clock.now), rgb_to_hsv(end.color).hue) < 1


def test_a_change_takes_no_longer_than_a_lamp_can_fade() -> None:
    show = house("Runner Wave", seconds_per_spot=60.0)
    show.strip.fill()
    show.run(62)

    another(show, 30.0, color1=GREEN, color2=RED, palette=Meta.COLORS_1_AND_2)
    show.run(9.99)

    # Half a minute was asked for. But after 10 seconds, all lamps have come to the path.
    assert all(times(show, lamp, 61) == [(62, 10.0)] for lamp in range(5))
    assert all(on_the_path(show, lamp) for lamp in range(5))


def test_another_pace_moves_no_colour_from_its_place() -> None:
    show = house("Runner Wave")
    show.run(10.5)
    planner = show.planner

    motion = replace(planner.course.motion, seconds_per_spot=2.0)
    planner.follow(replace(planner.course, motion=motion))
    show.run(9.4)

    # The tick that has begun ends when the longer one does. Until then, nobody is told anything.
    assert times(show, 0, 10) == [
        (10, 1.0),
        (11.5, 2.0),
        (13.5, 2.0),
        (15.5, 2.0),
        (17.5, 2.0),
        (19.5, 2.0),
    ]
    colors = [command.color for _, command in show.drivers[0].log]
    assert [rgb_to_hsv(color).hue for color in colors if color] == [60 * (n % 6) for n in range(16)]


def test_what_nobody_can_fade_over_is_a_jump() -> None:
    show = house("Runner Wave")
    show.run(10.5)

    show.planner.disturb(cut=True)  # it was plain white, which is another mode (S4)
    show.run(4)

    assert times(show, 0, 10) == [(10, 1.0), (11, 0.0), (12, 1.0), (13, 1.0), (14, 1.0)]


def test_into_the_dark_such_a_jump_leaves_no_faint_light() -> None:
    show = house("Runner Dark")
    show.run(0.5)

    show.planner.disturb(cut=True)
    show.run(1.9)

    # The first lamp was white. Its faintest light would be white as well.
    _, *later = show.drivers[0].log
    assert [(round(at, 3), command) for at, command in later] == [(1, Command(None, 0.0, 0.0))]


def test_the_level_of_the_strip_is_that_of_the_moment_when_a_fade_ends() -> None:
    show = house("Runner Wave")
    show.run(10)

    # From the tick 11 on, somebody dims the strip to a half, in two seconds.
    def dimming(ahead: float) -> float:
        return 1 - 0.5 * min(max(show.clock.now + ahead - 11, 0) / 2, 1)

    show.level = dimming
    show.run(5)

    commands = [command for at, command in show.drivers[0].log if at >= 9.9]
    levels = [command.level for command in commands]
    assert levels == [None, pytest.approx(0.75, abs=0.01), pytest.approx(0.5, abs=0.01), None, None]


# --- lamps that come and go -----------------------------------------------------------------------


def test_a_lamp_that_is_back_goes_on_with_the_others() -> None:
    show = house("Runner Wave", busy=0.1)
    show.run(5.5)
    lamp = show.drivers[1]
    lamp.there = False
    show.run(2.8)
    lamp.there, lamp.known = True, False
    show.run(4)

    assert times(show, 1, 5) == [(5, 1.0), (8.3, 0.7), (9, 1.0), (10, 1.0), (11, 1.0), (12, 1.0)]
    # Nobody knows what it shows. So it is told its brightness as well, and nothing may be left out.
    (back,) = [cue.command for at, number, cue in show.cues if number == 1 and 8 < at < 9]
    assert (back.level, back.anew) == (1.0, True)
    assert right(show, 1, 9.5)


def test_a_lamp_that_is_back_in_a_long_tick_soon_shows_something() -> None:
    show = house("Runner Wave", seconds_per_spot=20.0)
    show.strip.fill()
    show.run(45)
    lamp = show.drivers[1]
    lamp.there = False
    show.run(1)
    lamp.there, lamp.known = True, False
    # It goes to where it belongs by then, and not to where the tick ends.
    show.run(0.74)
    assert on_the_path(show, 1)
    show.run(1.5)
    assert on_the_path(show, 1)
    show.run(10.76)

    (at, soon), *rest = times(show, 1, 45)
    assert (at, soon) == (46, 0.7)
    assert [at for at, _ in rest] == [46.75, 50]
    assert sum(cue.late for _, _, cue in show.cues) == 0


def test_a_lamp_that_is_not_there_costs_nothing() -> None:
    show = house("Runner Wave")
    show.drivers[3].there = False

    show.run(20)

    assert show.drivers[3].log == []
    # The others get their ticks as if nothing had happened.
    assert all(times(show, lamp)[-1] == (19, 1.0) for lamp in (0, 1, 2, 4))
    assert not any(cue.late for _, _, cue in show.cues)


def test_a_lamp_that_refused_a_command_is_told_again() -> None:
    show = house("Runner Wave", busy=0.1)
    show.run(5.5)
    lamp = show.drivers[1]
    lamp.refuses = True
    show.run(1)
    lamp.refuses = False
    show.run(3)

    # It has not taken part in the tick 6, so this is no second command for that.
    refused = [at for at, _ in times(show, 1, 5.9) if at < 6.9]
    assert refused[0] == 6
    assert all(b - a >= 0.1 - 1e-6 for a, b in pairwise(refused))
    assert times(show, 1, 6.95) == [(7, 1.0), (8, 1.0), (9, 1.0)]
    assert right(show, 1, 8.5)


# --- fades that a lamp cannot make in one go ------------------------------------------------------


def test_nobody_is_told_a_longer_fade_than_was_ever_measured() -> None:
    show = house("Runner Wave", seconds_per_spot=25.0)
    show.run(60)

    assert times(show, 0, 25) == [(25, 8.3), (33.33, 8.3), (41.67, 8.3), (50, 8.3), (58.33, 8.3)]
    colors = [command.color for at, command in show.drivers[0].log if 25 <= at < 50]
    assert [rgb_to_hsv(color).hue for color in colors if color] == pytest.approx(
        [20, 40, 60], abs=1
    )


@pytest.mark.parametrize(
    ("busy", "airtime", "steps"),
    [
        (0.02, 0.0, 10),  # never more than ten a second,
        (0.3, 0.0, 2),  # one and a half times as long as it takes to answer,
        (0.8, 0.0, 1),
        (0.02, 0.04, 5),  # and no more than there is room for on the network
    ],
)
def test_a_lamp_that_only_jumps_goes_in_as_many_steps_as_it_can_follow(
    busy: float, airtime: float, steps: int
) -> None:
    show = house("Runner Wave", replace(STEPPER, airtime=airtime), busy=busy)
    show.run(20)

    assert [len(commands[0]) for commands in show.ticks()[5:20]] == [steps] * 15


# --- all lamps at once ----------------------------------------------------------------------------


@EFFECTS
def test_an_effect_can_go_on_as_if_all_lamps_had_come_in(effect: str) -> None:
    show = house(effect, seed=3)

    show.strip.fill()
    show.run(0.5)

    assert [len(driver.log) for driver in show.drivers] == [1] * 5


def test_a_lamp_that_nothing_has_come_to_shows_what_it_did_before() -> None:
    show = house("Runner Wave")
    planner = type(show.planner)(show.planner.course, before=[YELLOW] * 5)

    assert planner.colors == (YELLOW,) * 5
    planner.let_pass(1.0)
    assert planner.colors == (RED, YELLOW, YELLOW, YELLOW, YELLOW)
