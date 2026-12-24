"""Seeded randomness that is looked up by key instead of drawn in sequence.

A generator that hands out its numbers in turn makes every frame depend on all frames before it.
Here ``random(1, 7)`` is the same number whenever it is asked for, so any frame can be drawn on its
own: at any time, in any order and at any tick rate (R4, R5).
"""

from math import floor

_MASK = 2**64 - 1


def scramble(number: int) -> int:
    """Turn a whole number into an unrelated 64-bit one: the output step of SplitMix64."""
    number = (number + 0x9E3779B97F4A7C15) & _MASK
    number = ((number ^ (number >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
    number = ((number ^ (number >> 27)) * 0x94D049BB133111EB) & _MASK
    return number ^ (number >> 31)


class Random:
    """Random numbers for one strip. The same seed and key always give the same number."""

    __slots__ = ("_state",)

    def __init__(self, seed: int) -> None:
        """Start from any whole number."""
        self._state = scramble(seed)

    def __call__(self, *key: int) -> float:
        """Return the number for a key, from 0 up to but not including 1."""
        state = self._state
        for part in key:
            state = scramble(state ^ part)
        return _fraction(state)

    def noise(self, channel: int, x: float, y: float) -> float:
        """Return a number from 0 to 1 that changes smoothly over a plane.

        Points two units apart are unrelated, and so are the planes of different channels.
        """
        column, row = floor(x), floor(y)
        across, down = _smooth(x - column), _smooth(y - row)
        plane = scramble(self._state ^ channel)
        top = _between_columns(scramble(plane ^ row), column, across)
        bottom = _between_columns(scramble(plane ^ (row + 1)), column, across)
        return top + (bottom - top) * down


def _between_columns(state: int, column: int, across: float) -> float:
    left, right = _fraction(scramble(state ^ column)), _fraction(scramble(state ^ (column + 1)))
    return left + (right - left) * across


def _fraction(state: int) -> float:
    """Return a number from 0 up to 1 made of the 53 bits that a float holds exactly."""
    return (state >> 11) * 2.0**-53


def _smooth(part: float) -> float:
    """Ease a number from 0 to 1 in and out, so noise has no corners."""
    return part * part * (3 - 2 * part)
