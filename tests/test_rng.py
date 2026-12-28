"""Random numbers depend on the seed and the key, and on nothing else."""

from statistics import fmean

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.rng import Random, scramble

keys = st.lists(st.integers(-(2**70), 2**70), max_size=4)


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
