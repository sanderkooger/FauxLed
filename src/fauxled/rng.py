"""Seeded randomness that is looked up by key instead of drawn in sequence.

A generator that hands out its numbers in turn makes everything depend on what was asked before.
Here ``random(1, 7)`` is the same number whenever it is asked for, so what is left to chance is the
same at any time, in any order and after a restart (R4, R5).
"""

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
        return (state >> 11) * 2.0**-53  # of the 53 bits that a float holds exactly
