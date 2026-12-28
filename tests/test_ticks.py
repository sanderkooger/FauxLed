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
# Those with a spot of light, where all other lamps are off.
SPOTS = {"Runner Dark", "Runner Random"}
# Those whose brightness goes up and down. All others leave that of the strip alone.
BRIGHT = {"Aurora (native)", "Aurora 2 (native)", "Candle", *SPOTS}
FAINTEST = 1 / 255  # the least light that these bulbs have


def told(ticks: list[list[list[Command]]]) -> list[list[int]]:
    """Return how many commands each lamp got in each tick."""
    return [[len(commands) for commands in lamps] for lamps in ticks]


# --- the recipe that was seen on five real bulbs --------------------------------------------------


def test_the_recipe_of_the_live_run() -> None:
    # On 28 December 2026, this was sent by hand to five KAJPLATS bulbs, and looked smooth.
    recipe = house("Runner Wave", busy=0.6)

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
        assert lamps[number:] == [1] + [0] * (4 - number)
        if effect not in SPOTS:  # there, a lamp that is off is told nothing
            assert lamps[:number] == [1] * number
    # Nobody ever gets two. A lamp that has its next look already gets none, which is a matter of
    # chance in a candle, and of the slowest places of a sky in an aurora.
    full = counts[5:]
    assert {commands for lamps in full for commands in lamps} <= {0, 1}
    if effect == "Runner Wave":
        assert full == [[1] * 5] * 115
    if effect in SPOTS:  # A lamp lights up, one fades out, one is switched off,
        assert {sum(lamps) for lamps in full} == {3}  # and nobody else hears a thing.
    else:
        assert sum(map(sum, full)) >= 0.97 * 5 * 115


@EFFECTS
def test_every_command_is_what_the_effect_has_asked_for(effect: str) -> None:
    show = house(effect, seed=3, intensity=100)
    show.run(60)
    course = show.planner.course

    for lamp, driver in enumerate(show.drivers):
        color: RGB | None = None
        level: float | None = None
        sent = {round(at): command for at, command in driver.log}
        for tick in range(60):
            look = course.look(lamp, tick)
            if look is None:
                assert tick < lamp
                assert tick not in sent
                continue
            if look.dark:  # It is faint first, and off after that. Then it has no colour.
                shown = color if level is not None and level > FAINTEST else None
                wanted = 0.0 if shown is None else FAINTEST
            else:
                shown = look.color
                wanted = 1.0 if look.light is None else max(round(look.light * 255), 1) / 255
            news = shown if shown != color else None, wanted if wanted != level else None
            if news == (None, None):
                assert tick not in sent
            else:
                assert (sent[tick].color, sent[tick].level) == news
            color, level = shown, wanted


@EFFECTS
def test_only_an_effect_that_is_made_of_light_sends_any(effect: str) -> None:
    show = house(effect)

    show.run(60)

    later = [command for driver in show.drivers for _, command in driver.log[1:]]
    assert any(command.level is not None for command in later) == (effect in BRIGHT)
    for driver in show.drivers:
        # The first command has the brightness of the strip, because nobody else tells the lamp.
        assert driver.log[0].command.level is not None
    # And only one kind of them switches any lamp off.
    assert any(command.level == 0 for command in later) == (effect in SPOTS)


def test_a_lamp_that_has_its_colour_already_is_told_nothing() -> None:
    still = house("Runner Wave", palette=Meta.COLOR_1)

    still.run(100)

    assert [len(driver.log) for driver in still.drivers] == [1] * 5
    assert [driver.log[0].at for driver in still.drivers] == [0, 1, 2, 3, 4]


def test_a_colour_passes_from_lamp_to_lamp() -> None:
    show = house("Runner Wave", palette=9, length=8)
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
    show = house("Runner Wave", direction=direction)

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
    given = {
        command.transition
        for driver in show.drivers
        for _, command in driver.log
        if command.level != 0
    }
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
    """Return what a lamp was told by the end of each tick."""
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
            look, steps = course.look(lamp, tick), abilities.levels
            if look is None:
                assert (color, level) == (None, None)
                continue
            if look.dark:
                # One that can fade is at its faintest first, and off at the end of the next tick.
                before = course.look(lamp, tick - 1)
                fades = abilities.fading and before and not before.dark
                assert level == (1 / steps if fades else 0)
                continue
            assert color == look.color
            wanted = 1.0 if look.light is None else look.light
            # As bright as this lamp can be told, and never off.
            assert level == max(round(wanted * steps), 1) / steps


# --- lamps that go dark (docs/adr/0027) -----------------------------------------------------------


@pytest.mark.parametrize(("intensity", "fade"), [(0, 1.0), (128, 0.6), (255, 0.3)])
def test_the_lamp_behind_a_spot_fades_out_and_is_switched_off(intensity: int, fade: float) -> None:
    show = house("Runner Dark", busy=0.6, intensity=intensity)

    show.run(44.5)

    # Not every lamp can fade until it is off. So it fades to its faintest light in the tick in
    # which the spot leaves it, and is switched off with the next one. That is still one command
    # in a tick, also if the fade is over earlier.
    for lamp, driver in enumerate(show.drivers):
        wanted = []
        for run, first in enumerate(range(lamp, 45, 5)):
            wanted += [
                (first, Command(RAINBOW[run % 6], 1.0, fade, anew=run == 0)),
                (first + 1, Command(None, FAINTEST, fade)),
                (first + 2, Command(None, 0.0, 0.0)),
            ]
        sent = [(round(at, 3), command) for at, command in driver.log]
        assert sent == [(at, command) for at, command in wanted if at < 45]


@pytest.mark.parametrize("abilities", [KAJPLATS, STEPPER, SLUGGARD], ids=["bulb", "steps", "slow"])
def test_only_the_lamp_with_the_spot_gives_light(abilities: Abilities) -> None:
    show = house("Runner Dark", abilities)

    for tick in range(30):
        show.run(0.99)
        lights = [driver.shows(show.clock.now) for driver in show.drivers]
        light = [0.0 if look is None or look.dark else look.light for look in lights]
        lit, faint = tick % 5, (tick - 1) % 5
        assert light[lit] == pytest.approx(1, abs=0.02)
        assert (light[faint] or 0) <= 1 / abilities.levels + 0.02
        # All others give no light at all. The strip has light all the time, because the spot is
        # somewhere.
        assert [light[lamp] for lamp in range(5) if lamp not in (lit, faint)] == [0.0] * 3
        show.run(0.01)


@pytest.mark.parametrize("intensity", [128, 255])
def test_in_a_long_tick_a_lamp_is_off_as_soon_as_it_has_faded_out(intensity: int) -> None:
    show = house("Runner Dark", seconds_per_spot=10, intensity=intensity)
    fade = transition_for(intensity, 10)

    show.run(25)

    # Its faintest light is light, and nobody wants to look at that until the next tick begins.
    lit, faded, off = show.drivers[0].log
    assert (lit.at, faded.at) == (0, 10)
    assert faded.command.level == FAINTEST
    assert off.at == pytest.approx(10 + fade, abs=0.01)
    assert off.command == Command(None, 0.0, 0.0)


def test_a_lamp_with_short_fades_goes_dark_in_several_of_them() -> None:
    show = house("Runner Dark", SLUGGARD, seconds_per_spot=6)

    show.run(17)

    told = [(at, command.level, command.transition) for at, command in show.drivers[0].log]
    assert told[-4:] == [(6, 0.7, 2.0), (8, 0.3, 2.0), (10, 0.1, 2.0), (12, 0.0, 0.0)]


def test_a_lamp_that_cannot_fade_so_quickly_is_switched_off_at_once() -> None:
    show = house("Runner Dark", SLUGGARD, seconds_per_spot=0.5)

    show.run(2.4)

    # It only fades for whole seconds. To jump to its faintest light would be of no use to anybody.
    sent = [(round(at, 3), command) for at, command in show.drivers[0].log]
    assert sent == [
        (0, Command(RAINBOW[0], 1.0, 0.0, anew=True)),
        (0.5, Command(None, 0.0, 0.0)),
    ]


def test_a_strip_that_goes_on_switches_the_lamps_without_a_spot_off_at_once() -> None:
    show = house("Runner Dark")
    show.strip.fill()

    show.run(0.5)

    # Nobody knows what they show. To fade them out, they would have to be switched on first.
    (spot,), *others = [[command for _, command in driver.log] for driver in show.drivers]
    assert spot == Command(YELLOW, 1.0, 1.0, anew=True)
    assert others == [[Command(None, 0.0, 1.0, anew=True)]] * 4


def test_the_brightness_of_the_strip_is_that_of_the_spot() -> None:
    show = house("Runner Dark")
    show.level = lambda _: 0.4
    show.run(19.99)

    for driver in show.drivers:
        levels = [command.level for _, command in driver.log]
        assert {*levels[::3]} == {0.4}
        assert {*levels[1::3]} == {FAINTEST}
        assert {*levels[2::3]} <= {0.0}


# --- other kinds of lamps -------------------------------------------------------------------------


def test_a_lamp_that_cannot_fade_goes_in_steps() -> None:
    show = house("Runner Wave", STEPPER)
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
    show = house("Runner Wave", SLUGGARD, seconds_per_spot=6.0)
    show.run(60)

    _, (commands, *_), *_ = show.ticks(6.0)
    assert [command.transition for command in commands] == [2, 2, 2]
    hues = [rgb_to_hsv(command.color).hue for command in commands if command.color]
    assert hues == pytest.approx([20, 40, 60], abs=0.3)
    # And if a tick is not made of whole seconds, its fade is over a little sooner, never later.
    odd = house("Runner Wave", SLUGGARD, seconds_per_spot=1.9)
    odd.run(19)
    assert {command.transition for driver in odd.drivers for _, command in driver.log} == {1.0}


def test_lamps_of_different_brands_can_share_a_strip() -> None:
    kinds = [KAJPLATS, STEPPER, SLUGGARD, KAJPLATS, STEPPER]
    show = house("Runner Wave", kinds)

    show.run(29.99)

    for lamp in range(5):
        shown = [color for color, _ in last_of_each_tick(show, lamp, 30)[lamp:]]
        assert shown == [RAINBOW[number % 6] for number in range(30 - lamp)]
