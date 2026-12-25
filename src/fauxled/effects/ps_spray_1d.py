"""PS Spray 1D: a nozzle on the strip sprays drops, which fly along it and fade within 3 seconds.

- "Speed(+/-)": how fast they come out. In the middle they hardly do, below it they fly towards the
  start of the strip, and above it towards the end.
- "Intensity": how many there are, from one in eight seconds to two in a second.
- "Position": where the nozzle is.
- "Blur": how long the tail of a drop is.
- "Gravity(+/-)": what pulls at the drops. In the middle nothing does, below it they are pulled to
  the end of the strip, and above it to the start.
- "AgeColor": the colour of a drop changes while it flies. Otherwise each has its own.
- "Bounce": they bounce at the ends of the strip.
- "Position Color": the colour depends on the place on the strip.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from collections.abc import Iterator

from fauxled.color import RGB, added
from fauxled.effect import Context, Step, effect, scale
from fauxled.particles import STEP_MS, Particle, Particles, bounced, flare, lost, moved

DROP_MS = 2100  # from one drop to the next, with the slider in the middle
LIFE_MS, APPEAR_MS = 3000, 150
FASTEST = 0.8  # strips per second
UNEVEN = 0.06  # how much the speeds differ even if the slider is in the middle
PULL = 0.6  # strips per second per second
SECONDS = STEP_MS / 1000


def step(now: Step, particles: Particles) -> Iterator[Particle]:
    """Let the drops fly, and spray another one now and then."""
    settings, length = now.settings, now.length
    pull = (settings.custom3 - 16) / 15 * PULL * length * SECONDS
    for x, v, tail, age, hue, kind in moved(particles, settings.custom2):
        v -= pull
        if settings.check2:
            v = bounced(x, v, 0, length - 1, 0.7)
        if age < LIFE_MS and not lost((x, v, tail, age, hue, kind), length):
            yield x, v, tail, age, hue, kind

    if now.due(DROP_MS / scale(settings.intensity)):
        x = settings.custom1 / 255 * (length - 1)
        v = (settings.speed - 128) / 127 * FASTEST * (0.7 + 0.3 * now.random(0, now.number))
        v += UNEVEN * (2 * now.random(1, now.number) - 1)
        yield x, v * length, x, 0.0, now.random(2, now.number), 0


@effect("FX_MODE_PS1DSPRAY", default_palette="Party", step=step)
def ps_spray_1d(ctx: Context) -> RGB:
    """Add up the light of the drops."""
    lights = []
    for (x, _, _, age, hue, _), part in ctx.near(1.0, ctx.custom2):
        age += ctx.lag
        if ctx.check3:
            color = ctx.palette(x / ctx.length)
        else:
            color = ctx.palette(age / LIFE_MS) if ctx.check1 else ctx.palette(hue, moving=True)
        lights.append((color, part * flare(age, APPEAR_MS, LIFE_MS)))
    return added(ctx.color2, lights)
