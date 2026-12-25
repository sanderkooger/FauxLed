"""Particles: points that move along the strip, bounce, leave a tail and give light (ADR 0005).

WLED has a particle system, and this one was written for FauxLed from what WLED's documentation says
about it and from how its previews look. An effect keeps a tuple of particles and takes it on in
steps of the same length. Between two steps every particle goes straight on, so whatever changes its
speed never makes it jump.

A particle is a plain tuple of numbers, which is as fast as integers or lists and three times as
fast as an object with names. It is also what JSON can hold.
"""

from collections.abc import Iterable, Iterator
from math import inf
from operator import itemgetter

STEP_MS = 25  # of effect time; WLED draws about as often, 42 times a second
_STEP_S = STEP_MS / 1000

# Its place in pixels, where 0 is the middle of the first one; its speed in pixels per second; the
# end of its tail, a place too; its age in ms of effect time; its place in the palette; and a number
# with which an effect tells its particles or kinds of them apart.
type Particle = tuple[float, float, float, float, float, int]
type Particles = tuple[Particle, ...]

_LINGER = 2.4 / STEP_MS  # how long a tail is per step of the blur slider, as a part of a step


def moved(particles: Iterable[Particle], blur: int = 0) -> Iterator[Particle]:
    """Let a step pass: every particle goes on at its speed and gets older, and its tail follows.

    The tail ends where the particle was a moment ago: 0.6 seconds at a blur of 255.
    """
    follow = 1 / (1 + _LINGER * blur)
    for x, v, tail, age, hue, kind in particles:
        ahead = x + v * _STEP_S
        yield ahead, v, tail + (ahead - tail) * follow, age + STEP_MS, hue, kind


def lost(particle: Particle, length: int, width: float = 1.0) -> bool:
    """Return whether a particle has left the strip, and its tail too."""
    x, v, tail, *_ = particle
    edge = (width + 1) / 2
    return max(x, tail) < -edge if v < 0 else min(x, tail) > length - 1 + edge


def size(slider: int, length: int) -> float:
    """Return how many pixels a particle covers: 1 at least, and up to an eighth of the strip more.

    That is so at any length: on a short strip, a big spot would fill it. Nine are the most.
    """
    return 1 + slider / 255 * min(length / 8, 8)


def bounced(x: float, v: float, low: float, high: float, hardness: float = 1.0) -> float:
    """Return the speed of a particle that may not get past two places.

    If it would do so in the next step, it turns round and keeps a part of its speed.
    """
    ahead = x + v * _STEP_S
    if (ahead < low and v < 0) or (ahead > high and v > 0):
        return -v * hardness
    return v


# --- collisions -----------------------------------------------------------------------------------

_APART = 0.1  # how far balls that overlap get apart in a step, in pixels


def pushed(
    particles: Iterable[Particle],
    width: float,
    hardness: float = 1.0,
    low: float = -inf,
    high: float = inf,
) -> list[Particle]:
    """Let balls of the same weight bounce off each other and off a wall at both ends.

    Returns them in the order of their places, in which they stay. Those that would still get too
    close go on together, at the speed that they have on average. That is how a pile lies still.
    """
    balls = sorted(particles, key=itemgetter(0))
    places = [ball[0] for ball in balls]
    speeds = [bounced(ball[0], ball[1], low, high, hardness) for ball in balls]
    pairs = range(1, len(balls))
    for i in (*pairs, *reversed(pairs)):  # a push goes on to the next ball, whichever way
        closing = speeds[i - 1] - speeds[i]
        if closing > 0 and places[i] - places[i - 1] - closing * _STEP_S < width:
            middle = (speeds[i - 1] + speeds[i]) / 2
            speeds[i - 1] = middle - closing / 2 * hardness
            speeds[i] = middle + closing / 2 * hardness

    # Take away from each place the room that the balls before it need. Then the balls are at the
    # right distance if the places are in order, and a group that is not gets its average place.
    room = 0.0
    rooms: list[float] = []
    groups: list[tuple[float, int]] = []
    for i, (x, v) in enumerate(zip(places, speeds, strict=True)):
        if i:
            room += min(width, x - places[i - 1] + _APART)
        rooms.append(room)
        place, many = x + v * _STEP_S - room, 1
        while groups and groups[-1][0] > place:
            before, more = groups.pop()
            place = (before * more + place * many) / (more + many)
            many += more
        groups.append((place, many))
    squeezed = len(groups) < len(balls)
    if squeezed or (groups and (groups[0][0] < low or groups[-1][0] > high - room)):
        ends = [
            min(max(place, low), max(high - room, low))
            for place, many in groups
            for _ in range(many)
        ]
        speeds = [
            (end + own - x) / _STEP_S for end, own, x in zip(ends, rooms, places, strict=True)
        ]
    return [
        (x, v, tail, age, hue, kind)
        for (x, _, tail, age, hue, kind), v in zip(balls, speeds, strict=True)
    ]


# --- light ----------------------------------------------------------------------------------------

# A little light looks like a lot next to black. So that a pixel does not light up at once, its
# lightness is never more than three times the part of it that is covered, as in color.cover.
_LITTLE = 3**-1.5


def shining(
    particles: Iterable[Particle], here: float, lag: float, width: float = 1.0, blur: int = 0
) -> Iterator[tuple[Particle, float]]:
    """Yield the particles that shine on a pixel, each with the part of its light that it gives.

    ``lag`` is the time in ms since the last step. A particle covers ``width`` pixels, 1 or more. On
    its way from one pixel to the next it shares its light out between them, so that the light of
    the strip hardly changes. Its tail begins at its edge and gets evenly darker.
    """
    reach, half, seconds = (width + 1) / 2, (width - 1) / 2, lag / 1000
    follow = lag / STEP_MS / (1 + _LINGER * blur)
    for particle in particles:
        x, v = particle[0], particle[1]
        middle = x + v * seconds
        part = reach - abs(middle - here)
        light = 0.0 if part <= 0 else 27 * part**3 if part < _LITTLE else min(part, 1.0)
        if blur and light < 1:
            tail = particle[2]
            tail += (x + v * _STEP_S - tail) * follow
            behind, long = here - middle, tail - middle
            if behind * long > 0 and abs(behind) < abs(long) + reach:
                light = max(light, min(1 - (abs(behind) - half) / (abs(long) + 1), 1.0) ** 3)
        if light:
            yield particle, light


def flare(ms: float, appear_ms: float, life_ms: float = inf) -> float:
    """Return the light of a particle of this age, 0-1, that lights up and then slowly fades.

    To the eye, it does both evenly. Its age is negative until it is lit.
    """
    return (min(max(ms, 0.0) / appear_ms, 1.0) * max(1 - ms / life_ms, 0.0)) ** 3
