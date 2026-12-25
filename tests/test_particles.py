"""Particles: how they move, meet and give light. What the effects make of them is tested there."""

from itertools import pairwise
from math import inf

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.particles import (
    STEP_MS,
    Particle,
    bounced,
    flare,
    lost,
    moved,
    pushed,
    shining,
    size,
)

STEP = STEP_MS / 1000  # in seconds


def at(x: float, v: float = 0.0, tail: float | None = None) -> Particle:
    return x, v, x if tail is None else tail, 0.0, 0.0, 0


def light(
    particle: Particle, here: int, *, lag: float = 0, width: float = 1, blur: int = 0
) -> float:
    """Return the light that a particle gives to a pixel."""
    return sum(part for _, part in shining([particle], here, lag, width, blur))


# --- moving ---------------------------------------------------------------------------------------


def test_a_particle_goes_on_at_its_speed_and_gets_older() -> None:
    (particle,) = moved([(2.0, 4.0, 2.0, 0.5, 0.7, 3)])

    assert particle == (2.0 + 4 * STEP, 4.0, 2.0 + 4 * STEP, 0.5 + STEP_MS, 0.7, 3)


def after(steps: int, particle: Particle, blur: int) -> Particle:
    for _ in range(steps):
        (particle,) = moved([particle], blur)
    return particle


@pytest.mark.parametrize("v", [6.0, -6.0])
def test_the_tail_is_longer_the_faster_a_particle_is_and_the_higher_the_blur(v: float) -> None:
    def length(blur: int, v: float) -> float:
        x, _, tail, *_ = after(400, at(0, v), blur)
        return x - tail

    assert length(0, v) == 0
    assert 0 < length(50, v) / v < length(255, v) / v
    assert length(100, 2 * v) == pytest.approx(2 * length(100, v), rel=0.01)
    assert length(255, v) / v == pytest.approx(0.6, abs=0.02)  # seconds


def test_the_tail_catches_up_when_the_particle_stops() -> None:
    x, _, tail, *_ = after(400, at(5, 0, tail=2), 100)

    assert (x, tail) == (5, pytest.approx(5, abs=0.001))


# --- the ends of the strip ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x", "v", "expected"),
    [
        (3, 2, 2),  # nothing in its way
        (0, -2, 1),
        (7, 2, -1),
        (0, 2, 2),  # it is on its way back already
        (-1, 2, 2),  # it comes in from outside
    ],
)
def test_a_particle_turns_round_at_the_ends(x: float, v: float, expected: float) -> None:
    assert bounced(x, v, 0, 7, hardness=0.5) == expected


def test_a_particle_that_is_pulled_to_an_end_comes_to_rest_there() -> None:
    x, v = 5.0, 0.0
    places = []
    for _ in range(4000):
        x += v * STEP
        v = bounced(x, v - 8 * STEP, 0, 7, hardness=0.6)
        places.append(x)

    assert min(places) > -0.2
    assert max(places[-1000:]) < 0.05


def test_a_particle_is_lost_when_its_tail_has_left_the_strip_too() -> None:
    assert not lost(at(-0.5, -1), 8)
    assert lost(at(-1.01, -1), 8)
    assert not lost(at(-1.01, 1), 8)  # it comes in
    assert not lost(at(-1.01, -1), 8, width=2)
    assert not lost(at(-1.5, -1, tail=2), 8)
    assert lost(at(-1.5, -1, tail=-1.1), 8)
    assert not lost(at(9.5, 1, tail=6), 8)
    assert lost(at(9.5, 1, tail=8.1), 8)


def test_a_particle_is_wider_on_a_longer_strip() -> None:
    assert [size(0, length) for length in (1, 8, 800)] == [1, 1, 1]
    assert [size(255, length) for length in (8, 32, 64, 800)] == [2, 5, 9, 9]


# --- collisions -----------------------------------------------------------------------------------


def test_balls_that_meet_swap_their_speeds() -> None:
    balls = pushed([at(4.0, -3), at(2.9, 5)], 1)

    assert [(x, v) for x, v, *_ in balls] == [(2.9, -3), (4.0, 5)]


@pytest.mark.parametrize("way", [1, -1])
def test_a_push_goes_through_a_row_of_balls_at_once(way: int) -> None:
    row = pushed([at(way * 0.95, way * 5), *(at(way * x) for x in (2, 3, 4))], 1)

    assert {x: v for x, v, *_ in row} == {way * 0.95: 0, way * 2: 0, way * 3: 0, way * 4: way * 5}


def test_soft_balls_that_meet_go_on_together() -> None:
    balls = pushed([at(2.9, 5), at(4.0, -3)], 1, hardness=0)

    assert [v for _, v, *_ in balls] == [1, 1]


def test_balls_that_are_apart_or_move_apart_do_not_push_each_other() -> None:
    balls = [at(1, 5), at(3, -5), at(4, 5)]

    assert pushed(balls, 1) == balls


SPEED = st.floats(-20, 20)


@given(
    ways=st.lists(st.tuples(st.floats(0, 3), SPEED), min_size=2, max_size=8),
    hardness=st.floats(0, 1),
)
def test_balls_never_get_past_each_other_and_keep_their_momentum(
    ways: list[tuple[float, float]], hardness: float
) -> None:
    balls, x = [], 0.0
    for number, (gap, v) in enumerate(ways):
        x += 1 + gap
        balls.append((x, v, x, 0.0, 0.0, number))
    before = sum(v for _, v, *_ in balls)

    for _ in range(80):
        balls = list(moved(pushed(balls, 1, hardness)))
        assert [kind for *_, kind in balls] == list(range(len(balls)))
        assert min(b[0] - a[0] for a, b in pairwise(balls)) > 0.999

    assert sum(v for _, v, *_ in balls) == pytest.approx(before, abs=1e-6 * len(balls))


@pytest.mark.parametrize("pull", [8, -8])
@pytest.mark.parametrize("hardness", [0, 0.5, 1])
def test_balls_that_are_pulled_to_an_end_lie_side_by_side_there(
    pull: float, hardness: float
) -> None:
    balls = [at(x, 0) for x in (0.0, 2.5, 4.0, 7.0)]
    for _ in range(4000):
        balls = [
            (x, v * 0.97 + pull * STEP, tail, age, hue, kind)
            for x, v, tail, age, hue, kind in moved(balls)
        ]
        balls = pushed(balls, 1, hardness, 0, 7)
        assert balls[0][0] >= -0.001
        assert balls[-1][0] <= 7.001

    pile = [4, 5, 6, 7] if pull > 0 else [0, 1, 2, 3]
    assert [x for x, *_ in balls] == pytest.approx(pile, abs=0.1)


def test_more_balls_than_there_is_room_for_do_no_harm() -> None:
    balls = [at(x / 2, 1) for x in range(10)]
    for _ in range(100):
        balls = pushed(list(moved(balls)), 1, 0.5, 0, 3)

    assert all(-10 < x < 10 for x, *_ in balls)


def test_balls_push_each_other_apart_slowly_if_they_overlap() -> None:
    balls = [at(3), at(3)]
    gaps = [0.0]
    for _ in range(20):
        balls = pushed(list(moved(balls)), 1)
        gaps.append(balls[1][0] - balls[0][0])

    assert all(0 <= after - before < 0.11 for before, after in pairwise(gaps))
    assert gaps[-1] > 1


# --- light ----------------------------------------------------------------------------------------


def test_a_particle_on_a_pixel_gives_it_all_of_its_light_and_none_to_the_others() -> None:
    assert [light(at(3), here) for here in range(7)] == [0, 0, 0, 1, 0, 0, 0]


def test_a_particle_between_two_pixels_shares_its_light_out() -> None:
    for hundredths in range(101):
        x = 3 + hundredths / 100
        parts = [light(at(x), here) for here in (3, 4)]

        assert sum(parts) == pytest.approx(1, abs=0.17)
        assert light(at(x), 2) == light(at(x), 5) == 0
        assert parts[0] >= parts[1] or x > 3.5


def test_a_wider_particle_covers_more_pixels() -> None:
    assert [light(at(3), here, width=3) for here in range(7)] == [0, 0, 1, 1, 1, 0, 0]
    assert [light(at(3), here, width=2) for here in range(1, 6)] == [0, 0.5, 1, 0.5, 0]


@pytest.mark.parametrize("width", [1, 1.5, 4])
def test_the_light_of_a_particle_never_jumps(width: float) -> None:
    levels = [light(at(x / 1000, 9), 3, width=width) ** (1 / 3) for x in range(7000)]

    assert max(abs(b - a) for a, b in pairwise(levels)) < 0.004  # of 1, for a thousandth of a pixel


def test_the_tail_fades_evenly_and_is_behind_the_particle_only() -> None:
    levels = [light(at(8, 9, tail=4), here, blur=9) ** (1 / 3) for here in range(11)]

    assert levels == pytest.approx([0, 0, 0, 0, 0.2, 0.4, 0.6, 0.8, 1, 0, 0])


def test_the_tail_begins_at_the_edge_of_a_wide_particle() -> None:
    levels = [light(at(8, 9, tail=4), here, width=5, blur=9) ** (1 / 3) for here in range(12)]

    assert levels == pytest.approx([0, 0, 0.2, 0.4, 0.6, 0.8, 1, 1, 1, 1, 1, 0])


def test_between_two_steps_particle_and_tail_are_on_their_way_to_the_next_one() -> None:
    start = at(3, 8, tail=2)
    (end,) = moved([start], 100)
    for here in range(6):
        there = light(end, here, blur=100)
        almost = light(start, here, lag=STEP_MS * 0.9999, blur=100)

        assert almost == pytest.approx(there, abs=0.001)


def test_a_particle_may_be_anywhere() -> None:
    assert light(at(-1e9, 1e9), 3) == light(at(1e9, -1e9), 3) == 0
    assert bounced(1e9, 1e9, -inf, inf, hardness=1) == 1e9


def test_a_spark_lights_up_and_fades_evenly_to_the_eye() -> None:
    levels = [flare(ms, 100, 1000) ** (1 / 3) for ms in range(0, 1100, 50)]

    assert levels[0] == 0
    assert levels[2] == max(levels) == pytest.approx(0.9)
    assert levels[2:20] == pytest.approx([1 - ms / 1000 for ms in range(100, 1000, 50)])
    assert levels[-2:] == [0, 0]
    assert flare(1e9, 100) == 1  # it does not have to fade
    assert flare(-500, 100) == 0
