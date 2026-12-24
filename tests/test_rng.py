"""Random numbers depend on the seed and the key, and on nothing else."""

from statistics import correlation, fmean

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.rng import Random, scramble

keys = st.lists(st.integers(-(2**70), 2**70), max_size=4)
places = st.floats(-1e6, 1e6)


def test_the_generator_is_splitmix64() -> None:
    # The first three outputs of the reference implementation for seed 0. Integer arithmetic only,
    # so any language on any machine can reproduce them.
    golden_ratio = 0x9E3779B97F4A7C15

    assert [scramble(i * golden_ratio) for i in range(3)] == [
        0xE220A8397B1DCDAF,
        0x6E789E6AA1B965F4,
        0x06C45D188009454F,
    ]


@given(st.integers(), keys)
def test_numbers_lie_from_0_up_to_1(seed: int, key: list[int]) -> None:
    assert 0 <= Random(seed)(*key) < 1


def test_a_number_does_not_depend_on_what_was_asked_before() -> None:
    first, second = Random(7), Random(7)
    forwards = [first(1, i) for i in range(50)]
    backwards = [second(1, i) for i in reversed(range(50))]

    assert forwards == backwards[::-1]


def test_every_part_of_the_key_and_the_seed_matter() -> None:
    draws = [Random(1)(2, 3), Random(2)(2, 3), Random(1)(3, 2), Random(1)(2), Random(1)(2, 3, 0)]

    assert len(set(draws)) == len(draws)


def test_numbers_are_spread_evenly() -> None:
    random = Random(3)
    draws = [random(0, i) for i in range(10_000)]
    tenths = [sum(int(draw * 10) == tenth for draw in draws) for tenth in range(10)]

    assert fmean(draws) == pytest.approx(0.5, abs=0.01)
    assert all(900 < count < 1100 for count in tenths)


@given(places, places)
def test_noise_stays_within_0_and_1(x: float, y: float) -> None:
    assert 0 <= Random(5).noise(0, x, y) <= 1


@given(st.floats(-1000, 1000), st.floats(-1000, 1000))
def test_noise_has_no_steps(x: float, y: float) -> None:
    random = Random(5)

    # Smoothstep is never steeper than 1.5, and two numbers never differ by more than 1.
    assert abs(random.noise(0, x + 0.01, y) - random.noise(0, x, y)) < 0.0151
    assert abs(random.noise(0, x, y + 0.01) - random.noise(0, x, y)) < 0.0151


def test_noise_passes_through_the_numbers_of_its_grid() -> None:
    random = Random(5)

    assert random.noise(4, 3.0, -2.0) == random(4, -2, 3)


def test_distant_points_and_other_channels_are_unrelated() -> None:
    random = Random(5)
    points = [(i * 1.7, i * 0.9) for i in range(5000)]
    here = [random.noise(0, x, y) for x, y in points]

    assert abs(correlation(here, [random.noise(0, x + 2, y) for x, y in points])) < 0.05
    assert abs(correlation(here, [random.noise(1, x, y) for x, y in points])) < 0.05
