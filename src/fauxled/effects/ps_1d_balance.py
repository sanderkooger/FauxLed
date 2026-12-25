"""PS 1D Balance: the strip tilts like a seesaw, and balls roll to and fro on it.

At the end that is down they come to rest side by side.

- "Speed": how fast it tilts, and how fast everything else goes with it.
- "Intensity": how many balls there are, from one to two for every three pixels.
- "Hardness": how much speed the balls keep when they bounce off each other and off the ends.
- "Blur": how long the tail of a ball is.
- "Tilt": how steep it gets, and so how fast the balls roll.
- "Position Color": the colour depends on the place on the strip. Otherwise every ball has its own.
- "Wrap": a ball that rolls off one end comes back at the other.
- "Random": the strip does not tilt evenly, but as it likes.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from collections.abc import Iterable
from math import pi, sin

from fauxled.color import RGB, added
from fauxled.effect import Context, Step, effect
from fauxled.particles import STEP_MS, Particle, Particles, flare, lost, moved, pushed

SWING_MS, SWING_MS_PER_PIXEL = 2000, 170  # the time that the strip is tilted to one side
SLOWEST, FASTER = 2.0, 0.045  # pixels per second at the steepest, and strips per second on top
FLAT, STEEPER = 0.4, 0.15  # how much of that at a tilt of 0, and for every step more
BRAKE_MS = 1000
UNEVEN = 0.2  # how much faster or slower than the average a ball may be, so that they spread out
APPEAR_MS = 500


def _tilt(now: Step) -> float:
    """Return how steep the strip is, from -1 to 1. At first it goes down to the end."""
    swings = now.number * STEP_MS / (SWING_MS + SWING_MS_PER_PIXEL * now.length)
    if now.settings.check3:
        return min(max(2.4 * now.random.noise(0, swings, 0) - 1.2, -1.0), 1.0)
    return sin(pi * swings)


def step(now: Step, particles: Particles) -> Iterable[Particle]:
    """Let the balls roll down, and push each other."""
    settings, length = now.settings, now.length
    many = max(round(0.65 * length * settings.intensity / 255), 1)
    fastest = (SLOWEST + FASTER * length) * (FLAT + STEEPER * settings.custom3)
    rolls = _tilt(now) * fastest * STEP_MS / BRAKE_MS
    keeps = 1 - STEP_MS / BRAKE_MS
    balls: list[Particle] = []
    for x, v, tail, age, hue, kind in moved(particles, settings.custom2):
        if kind >= many:
            continue
        if settings.check2 and lost((x, v, tail, age, hue, kind), length):
            x = tail = -1.0 if v > 0 else float(length)  # where it cannot be seen yet
        # Its colour is random, so it can say how easily the ball rolls as well.
        v = v * keeps + rolls * (1 - UNEVEN + 2 * UNEVEN * hue)
        balls.append((x, v, tail, age, hue, kind))
    for kind in range(len(balls), many):
        x = (kind + 0.5) * length / many - 0.5  # evenly spread
        balls.append((x, 0.0, x, 0.0, now.random(kind), kind))
    ends = () if settings.check2 else (0, length - 1)
    return pushed(balls, 1.0, settings.custom1 / 255, *ends)


@effect("FX_MODE_PSBALANCE", default_palette="Analogous", step=step)
def ps_1d_balance(ctx: Context) -> RGB:
    """Add up the light of the balls."""
    lights = []
    for (x, _, _, age, hue, _), part in ctx.near(1.0, ctx.custom2):
        color = ctx.palette(x / ctx.length) if ctx.check1 else ctx.palette(hue, moving=True)
        lights.append((color, part * flare(age + ctx.lag, APPEAR_MS)))
    return added(ctx.color2, lights)
