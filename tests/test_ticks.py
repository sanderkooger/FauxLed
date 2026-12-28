"""The contract of all native effects: one command for each lamp in each tick (docs/adr/0025).

Everything here is what a lamp is really sent, at the other end of the engine. So these tests know
what was seen on real bulbs, and nothing of how the engine gets there.
"""

from itertools import pairwise

import pytest
from backends import KAJPLATS, SLUGGARD, STEPPER, House, house

from fauxled.color import RGB, rgb_to_hsv
from fauxled.driver import Abilities, Command
from fauxled.native import MAX_INTENSITY, Motion, transition_for
from fauxled.natives import NATIVES
from fauxled.palette import Meta

RED, YELLOW, GREEN = RGB(255, 0, 0), RGB(255, 255, 0), RGB(0, 255, 0)
CYAN, BLUE, MAGENTA = RGB(0, 255, 255), RGB(0, 0, 255), RGB(255, 0, 255)
RAINBOW = (RED, YELLOW, GREEN, CYAN, BLUE, MAGENTA)

NAMES = [spec.name for spec in NATIVES.values()]
EFFECTS = pytest.mark.parametrize("effect", NAMES)
# Those whose brightness goes up and down. All others leave that of the strip alone.
BRIGHT = {"Aurora (native)", "Aurora 2 (native)", "Candle"}


def told(ticks: list[list[list[Command]]]) -> list[list[int]]:
    """Return how many commands each lamp got in each tick."""
    return [[len(commands) for commands in lamps] for lamps in ticks]


# --- the recipe that was seen on five real bulbs --------------------------------------------------


def test_the_recipe_of_the_live_run() -> None:
    # On 28 December 2026, this was sent by hand to five KAJPLATS bulbs, and looked smooth.
    recipe = house("Runner", busy=0.6)

    recipe.run(44.5)

    ticks = recipe.ticks()
    assert len(ticks) == 45
    for number, lamps in enumerate(ticks):
        for lamp, commands in enumerate(lamps):
            if lamp > number:
                assert commands == []  # its first colour has not arrived yet
                continue
            (command,) = commands
            assert command.color == RAINBOW[(number - lamp) % 6]
            assert command.transition == 1.0
            # The brightness is that of the strip. A lamp hears of it once, and never again.
            assert command.level == (1.0 if number == lamp else None)
    assert sum(len(driver.log) for driver in recipe.drivers) == 1 + 2 + 3 + 4 + 5 * 41 == 215


# --- one command for each lamp in each tick -------------------------------------------------------


@EFFECTS
@pytest.mark.parametrize("seconds", [0.5, 1.0, 2.5])
def test_the_lamps_come_in_one_by_one_and_then_get_one_command_per_tick(
    effect: str, seconds: float
) -> None:
    show = house(effect, seconds_per_spot=seconds, seed=3)

    show.run(120 * seconds)

    counts = told(show.ticks(seconds, 120))
    # The first tick is for the first lamp only, the second one for two of them, and so on.
    for number, lamps in enumerate(counts[:5]):
        assert lamps == [1] * (number + 1) + [0] * (4 - number)
    # Nobody ever gets two. A lamp that has its next look already gets none, which is a matter of
    # chance in a candle, and of the slowest places of a sky in an aurora.
    full = counts[5:]
    assert {commands for lamps in full for commands in lamps} <= {0, 1}
    if effect == "Runner":
        assert full == [[1] * 5] * 115
    assert sum(map(sum, full)) >= 0.97 * 5 * 115


@EFFECTS
def test_every_command_is_what_the_effect_has_asked_for(effect: str) -> None:
    show = house(effect, seed=3, intensity=100)
    show.run(60)
    course = show.planner.course

    for lamp, driver in enumerate(show.drivers):
        color = level = None
        sent = {round(at): command for at, command in driver.log}
        for tick in range(60):
            look = course.look(lamp, tick)
            if look is None:
                assert tick < lamp
                assert tick not in sent
                continue
            wanted = 1.0 if look.light is None else max(round(look.light * 255), 1) / 255
            news = look.color if look.color != color else None, wanted if wanted != level else None
            if news == (None, None):
                assert tick not in sent
            else:
                assert (sent[tick].color, sent[tick].level) == news
            color, level = look.color, wanted


@EFFECTS
def test_only_an_effect_that_is_made_of_light_sends_any(effect: str) -> None:
    show = house(effect)

    show.run(60)

    later = [command for driver in show.drivers for _, command in driver.log[1:]]
    assert any(command.level is not None for command in later) == (effect in BRIGHT)
    for driver in show.drivers:
        # The first command has the brightness of the strip, because nobody else tells the lamp.
        assert driver.log[0].command.level is not None
        assert all(command.level != 0 for _, command in driver.log)  # that would switch it off


def test_a_lamp_that_has_its_colour_already_is_told_nothing() -> None:
    still = house("Runner", palette=Meta.COLOR_1)

    still.run(100)

    assert [len(driver.log) for driver in still.drivers] == [1] * 5
    assert [driver.log[0].at for driver in still.drivers] == [0, 1, 2, 3, 4]


def test_a_colour_passes_from_lamp_to_lamp() -> None:
    show = house("Runner", palette=9, length=8)
    show.run(40)

    shown = [[lamps[lamp][0].color for lamps in show.ticks()[lamp:40]] for lamp in range(8)]

    for one, other in pairwise(shown):
        assert other == one[: len(other)]


@pytest.mark.parametrize(
    ("direction", "first"),
    [
        ("forward", [[0], [0, 1], [0, 1, 2], [0, 1, 2, 3], [0, 1, 2, 3, 4]]),
        ("backward", [[4], [3, 4], [2, 3, 4], [1, 2, 3, 4], [0, 1, 2, 3, 4]]),
        ("center_out", [[2], [1, 2, 3], [0, 1, 2, 3, 4]]),
        ("edges_in", [[0, 4], [0, 1, 3, 4], [0, 1, 2, 3, 4]]),
        ("back_and_forth", [[0], [0, 1], [0, 1, 2], [0, 1, 2, 3], [0, 1, 2, 3, 4]]),
    ],
)
def test_the_lamps_come_in_where_the_wave_does(direction: str, first: list[list[int]]) -> None:
    show = house("Runner", direction=direction)

    show.run(60)

    counts = told(show.ticks(count=60))
    assert [[lamp for lamp, n in enumerate(lamps) if n] for lamps in counts[: len(first)]] == first
    # Not even a wave that turns round leaves a lamp out, or tells it anything twice.
    assert counts[len(first) :] == [[1] * 5] * (60 - len(first))


# --- the transition is the intensity --------------------------------------------------------------


def test_the_transition_follows_from_the_intensity() -> None:
    # The two ends were seen on real bulbs: a glide, and a snap with a soft edge.
    assert transition_for(0, 1.0) == 1.0
    assert transition_for(MAX_INTENSITY, 1.0) == pytest.approx(0.3)
    assert transition_for(0, 2.5) == 2.5
    # Between them, more intensity never means a longer transition, and none is longer than a tick.
    for tick in (0.25, 0.3, 0.5, 1.0, 2.5, 60.0):
        times = [transition_for(intensity, tick) for intensity in range(MAX_INTENSITY + 1)]
        assert times == sorted(times, reverse=True)
        assert times[0] == tick
        assert times[-1] == pytest.approx(min(tick, 0.3))


@EFFECTS
@pytest.mark.parametrize("seconds", [0.5, 1.0, 2.5])
@pytest.mark.parametrize("intensity", [0, 100, 255])
def test_every_command_has_the_transition_of_the_intensity(
    effect: str, seconds: float, intensity: int
) -> None:
    show = house(effect, seconds_per_spot=seconds, intensity=intensity, busy=0.1)

    show.run(30 * seconds)

    wanted = transition_for(intensity, seconds)
    given = {command.transition for driver in show.drivers for _, command in driver.log}
    # Bulbs count in tenths of a second. What is left over makes a fade shorter and never longer.
    assert len(given) == 1
    (transition,) = given
    assert transition is not None
    assert transition <= seconds
    assert wanted - 0.1 < transition <= wanted + 1e-9
    assert transition * 10 == pytest.approx(round(transition * 10))


def test_the_intensity_is_the_default_that_was_seen_to_be_smooth() -> None:
    assert (Motion().seconds_per_spot, Motion().intensity) == (1.0, 0)


# --- other backends -------------------------------------------------------------------------------


def last_of_each_tick(show: House, lamp: int, count: int) -> list[tuple[RGB | None, float | None]]:
    """Return what a lamp shows at the end of each tick."""
    color, level, shown = None, None, []
    for lamps in show.ticks(count=count):
        for command in lamps[lamp]:
            color = command.color or color
            level = level if command.level is None else command.level
        shown.append((color, level))
    return shown


@EFFECTS
@pytest.mark.parametrize("abilities", [KAJPLATS, STEPPER, SLUGGARD], ids=["bulb", "steps", "slow"])
def test_every_backend_shows_the_same_effect(effect: str, abilities: Abilities) -> None:
    # The effects have not been touched for any of these lamps: they do not know which it is.
    show = house(effect, abilities, seed=3)
    show.run(39.99)
    course = show.planner.course

    for lamp in range(5):
        for tick, (color, level) in enumerate(last_of_each_tick(show, lamp, 40)):
            look = course.look(lamp, tick)
            if look is None:
                assert (color, level) == (None, None)
                continue
            assert color == look.color
            wanted = 1.0 if look.light is None else look.light
            # As bright as this lamp can be told, and never dark.
            steps = abilities.levels
            assert level == max(round(wanted * steps), 1) / steps


def test_a_lamp_that_cannot_fade_goes_in_steps() -> None:
    show = house("Runner", STEPPER)
    show.run(20)

    # As many as it can follow, evenly over the tick, and each of them is on the way to the next
    # colour. The last one is the colour that the effect has asked for.
    _, (commands, *_), *_ = show.ticks()
    assert len(commands) == 10
    assert {command.transition for driver in show.drivers for _, command in driver.log} == {None}
    hues = [rgb_to_hsv(command.color).hue for command in commands if command.color]
    assert hues == pytest.approx([6 * step for step in range(1, 11)], abs=0.3)
    times = [at for at, _ in show.drivers[0].log if 1 <= at < 2]
    assert [b - a for a, b in pairwise(times)] == pytest.approx([0.1] * 9)


def test_a_lamp_with_short_fades_makes_several_of_them() -> None:
    show = house("Runner", SLUGGARD, seconds_per_spot=6.0)
    show.run(60)

    _, (commands, *_), *_ = show.ticks(6.0)
    assert [command.transition for command in commands] == [2, 2, 2]
    hues = [rgb_to_hsv(command.color).hue for command in commands if command.color]
    assert hues == pytest.approx([20, 40, 60], abs=0.3)
    # And if a tick is not made of whole seconds, its fade is over a little sooner, never later.
    odd = house("Runner", SLUGGARD, seconds_per_spot=1.9)
    odd.run(19)
    assert {command.transition for driver in odd.drivers for _, command in driver.log} == {1.0}


def test_lamps_of_different_brands_can_share_a_strip() -> None:
    kinds = [KAJPLATS, STEPPER, SLUGGARD, KAJPLATS, STEPPER]
    show = house("Runner", kinds)

    show.run(29.99)

    for lamp in range(5):
        shown = [color for color, _ in last_of_each_tick(show, lamp, 30)[lamp:]]
        assert shown == [RAINBOW[number % 6] for number in range(30 - lamp)]
