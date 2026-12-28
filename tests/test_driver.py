"""The boundary between the engine and the lamps: what a backend promises, and gets (docs/adr/0026).

How the native effects look on several of them is in test_ticks.py.
"""

import ast
import re
import sys
from dataclasses import replace
from math import inf
from pathlib import Path

import pytest
from backends import KAJPLATS, STEPPER, WIRE, Clock, FakeDriver, WireDriver, house

import fauxled
from fauxled.color import RGB, dimmed
from fauxled.driver import Command, Fading, Mode
from fauxled.engine import Engine, Strip
from fauxled.natives import NATIVES

SOURCE = Path(fauxled.__file__).parent
SIDE = ("engine.py", "planner.py", "native.py", "ring.py", "effect.py", "natives/*.py")
BRANDS = re.compile(r"(?i:ikea|kajplats|zigbee|home.?assistant)|\bMatter\b")


# --- the capability record ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("asked", "told"),
    [
        (1.0, 1.0),
        (0.65, 0.6),  # shorter rather than longer, so that it is over when the next one comes
        (0.3, 0.3),
        (0.29, 0.0),  # nobody knows what the lamp makes of that, so it does not fade
        (0.0, 0.0),
        (10.04, 10.0),
        (60.0, 10.0),
        (inf, 10.0),
        (0.1 + 0.2, 0.3),  # which is a little more than 0.3 for a computer,
        (0.7 - 0.1, 0.6),  # and this a little less than 0.6
    ],
)
def test_a_transition_is_one_that_the_lamp_keeps_to(asked: float, told: float) -> None:
    fading = Fading(step=0.1, shortest=0.3, longest=10.0)

    assert fading.fit(asked) == pytest.approx(told, abs=1e-9)


def test_a_brand_can_have_other_steps() -> None:
    assert [Fading(1.0, 1.0, 2.0).fit(asked) for asked in (0.9, 1.9, 5)] == [0, 1, 2]
    assert Fading(0.05, 0.0, 60.0).fit(0.12) == pytest.approx(0.1)


def test_a_brightness_is_one_that_the_lamp_has_and_never_dark() -> None:
    ten = replace(KAJPLATS, levels=10)

    assert [ten.level(light) for light in (1, 0.52, 0.04, 0)] == [1, 0.5, 0.1, 0.1]
    assert KAJPLATS.level(0.5) == pytest.approx(0.5, abs=1 / 255)


@pytest.mark.parametrize(
    ("modes", "apart"),
    [
        ({Mode.COLOR, Mode.TEMPERATURE}, True),
        ({Mode.COLOR, Mode.TEMPERATURE, Mode.WHITE}, True),
        ({Mode.COLOR}, False),
        ({Mode.TEMPERATURE}, False),
        ({Mode.WHITE}, False),
    ],
)
def test_who_has_two_kinds_of_light_cannot_fade_between_them(modes: set[Mode], apart: bool) -> None:
    assert replace(KAJPLATS, modes=frozenset(modes)).white_apart == apart


# --- what the engine does with its drivers --------------------------------------------------------


def strip() -> Strip:
    made = Strip(["one", "two"])
    made.select("Runner Wave")
    made.fill()
    return made


def test_every_fixture_has_a_driver() -> None:
    with pytest.raises(ValueError, match="every fixture of the strip needs a driver"):
        Engine(strip(), [FakeDriver(Clock())])


def test_a_round_can_be_done_in_three_places() -> None:
    # A backend may live in an event loop, and have its computing done somewhere else.
    drivers = [FakeDriver(Clock()), FakeDriver(Clock())]
    engine = Engine(strip(), drivers)

    lamps = engine.ask()
    round_ = engine.plan(lamps)
    assert [driver.log for driver in drivers] == [[], []]  # that was only computing
    assert [len(message or ()) for message in round_.messages] == [1, 1]

    engine.tell(round_)
    for driver, cue in zip(drivers, round_.plan.cues, strict=True):
        assert cue is not None
        assert [sent.command for sent in driver.log] == [cue.command]


def test_nobody_is_told_anything_who_is_not_there() -> None:
    clock = Clock()
    here, gone = drivers = [FakeDriver(clock), FakeDriver(clock, there=False)]

    plan = Engine(strip(), drivers).drive()

    assert plan.cues[1] is None
    assert [len(driver.log) for driver in (here, gone)] == [1, 0]


def test_a_backend_may_find_that_there_is_nothing_to_send() -> None:
    class Deaf(FakeDriver):
        def translate(self, command: Command) -> None:
            assert command.anew  # it was asked, and has nothing to say

    deaf, other = drivers = [Deaf(Clock()), FakeDriver(Clock())]

    Engine(strip(), drivers).drive()

    assert (deaf.log, len(other.log)) == ([], 1)


# --- a backend that has nothing in common with the first one --------------------------------------


@pytest.mark.parametrize("effect", [spec.name for spec in NATIVES.values()])
def test_an_effect_plays_on_a_wire_as_it_does_on_bulbs(effect: str) -> None:
    # The messages of this backend are bytes. No effect was changed for that, or for anything else.
    wire = bytearray(15)
    on = Strip([f"address {number}" for number in range(5)], seed=4)
    on.select(effect)
    engine = Engine(on, [WireDriver(wire, address) for address in range(5)])

    now = 0.0
    for tick in range(60):
        while now < tick + 1 - 1e-6:
            plan = engine.drive()
            wake = min(plan.wake, tick + 1 - now)
            on.let_pass(1000 * wake)
            now += wake
        # At the end of every tick, all lamps are where the effect wants them.
        looks = [plan.course.look(lamp, tick) for lamp in range(5)]
        wanted = [RGB(0, 0, 0) if look is None else look.shown for look in looks]
        shown = [RGB(*wire[start : start + 3]) for start in range(0, 15, 3)]
        for one, other in zip(shown, wanted, strict=True):
            assert max(abs(a - b) for a, b in zip(one, other, strict=True)) <= 1


def test_a_backend_only_gets_what_its_lamps_can_do() -> None:
    for abilities in (KAJPLATS, STEPPER, WIRE):
        show = house("Aurora (native)", abilities, intensity=60)
        show.run(30)
        commands = [command for driver in show.drivers for _, command in driver.log]
        times = {command.transition for command in commands}
        if abilities.fading is None:
            assert times == {None}
        else:
            assert times == {abilities.fading.fit(show.planner.course.transition)}
        levels = {command.level for command in commands if command.level is not None}
        steps = abilities.levels
        assert levels == {round(level * steps) / steps for level in levels}


def test_the_wire_keeps_what_a_command_leaves_out() -> None:
    lamp = WireDriver(bytearray(3), 0)

    assert lamp.translate(Command(RGB(255, 0, 0), 0.5)) == bytes(dimmed(RGB(255, 0, 0), 0.5))
    assert lamp.translate(Command(color=RGB(0, 255, 0))) == bytes(dimmed(RGB(0, 255, 0), 0.5))
    assert lamp.translate(Command(level=1.0)) == bytes(RGB(0, 255, 0))


# --- who may know whom ----------------------------------------------------------------------------


def imported(module: str) -> set[str]:
    """Return which modules of FauxLed a module needs, and those that they need."""
    found, left = set(), [module]
    while left:
        name = left.pop()
        if name in found:
            continue
        found.add(name)
        path = Path(sys.modules[name].__file__ or "")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("fauxled"):
                assert node.module is not None
                left.append(node.module)
    return found


def test_no_effect_can_reach_the_engine_or_a_lamp() -> None:
    for spec in NATIVES.values():
        needed = imported(spec.look.__module__)
        assert "fauxled.native" in needed
        assert needed.isdisjoint({"fauxled.driver", "fauxled.planner", "fauxled.engine"})


def test_the_boundary_does_not_know_what_is_on_either_side() -> None:
    assert imported("fauxled.driver") == {"fauxled.driver", "fauxled.color"}


def test_no_brand_is_known_on_this_side_of_the_boundary() -> None:
    paths = [path for pattern in SIDE for path in SOURCE.glob(pattern)]
    found = {path.name: BRANDS.findall(path.read_text(encoding="utf-8")) for path in paths}

    assert len(found) == 12
    assert {name: brands for name, brands in found.items() if brands} == {}
