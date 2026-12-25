"""PS Fire 1D: flames rise from the embers at the start of the strip and cool down on their way.

What is hot has the colours at the end of the palette, and what is cool those at its beginning.
Between the flames there are small ones. These are so faint that they do not count as flashes.

- "Speed": how fast the flames rise.
- "Intensity": how hot the fire is: how high the flames get, and how many there are.
- "Cooling": how soon they cool down. The higher it is, the lower they stay.
- "Blur": how long the tail of a flame is.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from collections.abc import Iterator

from fauxled.color import RGB, added, faint
from fauxled.effect import Context, Step, effect
from fauxled.particles import STEP_MS, Particle, Particles, lost, moved

SLOWEST, FASTEST = 0.32, 0.47  # how fast the flames rise, in strips per second
LOWEST, HIGHEST = 0.7, 1.3  # how high the slowest and the fastest get, compared with others
SHORTEST_MS, LONGEST_MS = 300, 400  # from one flame to the next
SMALL = 300  # pixels, on which there would be a new small flame in every step
COOLER = 0.4  # where the colours of the small flames begin
FLICKER_MS = 150  # of the embers


def step(now: Step, particles: Particles) -> Iterator[Particle]:
    """Let the flames rise and cool down, and add one now and then."""
    settings, length = now.settings, now.length
    heat = settings.intensity / 255
    high = (0.65 + heat) * (1.25 - 0.9 * settings.custom1 / 255) * length
    slowest = SLOWEST * length
    higher = (HIGHEST - LOWEST) / (FASTEST - SLOWEST) / length  # for every pixel per second more
    for x, v, tail, age, cool, kind in moved(particles, settings.custom2):
        cool += v * STEP_MS / 1000 / (high * (LOWEST + (v - slowest) * higher))
        if cool < 1 and not lost((x, v, tail, age, cool, kind), length, 2.0):
            yield x, v, tail, age, cool, kind

    v = slowest + (FASTEST * length - slowest) * now.random(1, now.number)
    if now.due(LONGEST_MS - (LONGEST_MS - SHORTEST_MS) * heat):
        yield -1.5, v, -1.5, 0.0, 0.0, now.number
    elif now.random(2, now.number) < length / SMALL:
        yield -1.5, v, -1.5, 0.0, COOLER, -now.number  # negative because it is a small one


@effect("FX_MODE_PSFIRE1D", default_palette="Fire", step=step)
def ps_fire_1d(ctx: Context) -> RGB:
    """Add the light of the flames to that of the embers."""
    lights = []
    embers = 1 - ctx.x / (1 + ctx.length / 20)
    if embers > 0:
        glow = 0.7 + 0.3 * ctx.random.noise(3, ctx.t / FLICKER_MS, ctx.x)
        lights.append((ctx.palette(glow), embers))
    for (_, _, _, _, cool, kind), part in ctx.near(2.0, ctx.custom2):
        color = ctx.palette(1 - cool)
        part *= min(2 - 2 * cool, 1.0) ** 3
        lights.append((color, part if kind > 0 else part * faint(color)))
    return added(ctx.color2, lights)
