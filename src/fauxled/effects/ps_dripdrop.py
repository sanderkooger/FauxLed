"""PS DripDrop: drops fall from the end of the strip to its start faster and faster, and splash.

Every drop has a colour of its own, and so has its splash.

- "Intensity": how often a drop falls, from every three seconds to twice a second.
- "Splash": how high it splashes, and with how many droplets. They are too faint to be a flash.
- "Blur": how long the tail is that everything leaves behind.
- "Gravity": how much faster the drops get. At 0 they fall at an even speed.
- "Rain": the drops begin anywhere on the strip and do not splash. Their colours change on the way.
- "PushSplash": the droplets of a splash push each other apart.
- "Smooth": everything is two pixels wide instead of one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from collections.abc import Iterator

from fauxled.color import RGB, added, faint
from fauxled.effect import Context, Step, effect
from fauxled.particles import STEP_MS, Particle, Particles, flare, moved, pushed

DROP, PUDDLE, DROPLET = range(3)
SLOWEST_MS, FASTEST_MS = 3000, 600  # from one drop to the next
HIDDEN_MS = 800  # how long a drop has been falling at most when it can be seen in the rain
FALL = 0.45  # how fast a drop is at first, in strips per second
SPLASH = 0.5  # how fast the fastest droplet is, in strips per second
MOST = 11  # droplets
APPEAR_MS, SPREAD_MS, DRY_MS = 250, 100, 1100
SECONDS = STEP_MS / 1000


def _width(smooth: bool) -> float:
    return 2.0 if smooth else 1.0


def _splash(now: Step, hue: float) -> Iterator[Particle]:
    strength = now.settings.custom1 / 255
    for droplet in range(round(strength * min(1 + now.length / 4, MOST))):
        speed = strength * SPLASH * (1 - 0.6 * now.random(droplet, now.number))
        yield 0.0, speed * now.length, 0.0, 0.0, hue, DROPLET


def step(now: Step, particles: Particles) -> Iterator[Particle]:
    """Let everything fall, and turn a drop that has landed into a puddle and droplets."""
    settings, length = now.settings, now.length
    faster = settings.custom3 / 35 * length * SECONDS
    droplets: list[Particle] = []
    for x, v, tail, age, hue, kind in moved(particles, settings.custom2):
        if kind == DROP and x <= 0:
            yield 0.0, 0.0, tail, 0.0, hue, PUDDLE
            if not settings.check1:
                droplets.extend(_splash(now, hue))
            continue
        if kind != DROP and age >= DRY_MS:
            continue
        v = max(v - faster, -x / SECONDS)  # so that it lands right on the first pixel
        if kind == DROPLET:
            droplets.append((x, v, tail, age, hue, kind))
        else:
            yield x, v, tail, age, hue, kind
    yield from pushed(droplets, 1.0, 0.5, 0.0) if settings.check2 else droplets

    if now.due(SLOWEST_MS - (SLOWEST_MS - FASTEST_MS) * settings.intensity / 255):
        # It comes in from beyond the end, and need not appear. In the rain, it is hidden at first.
        age = -HIDDEN_MS * now.random(0, now.number) if settings.check1 else APPEAR_MS
        x = length - 1 + (_width(settings.check3) + 1) / 2
        yield x, -FALL * length, x, age, now.random(1, now.number), DROP


@effect("FX_MODE_PSDRIP", default_palette="Party", step=step)
def ps_dripdrop(ctx: Context) -> RGB:
    """Add up the light of the drops and of what is left of them."""
    lights, splash = [], []
    for (x, _, _, age, hue, kind), part in ctx.near(_width(ctx.check3), ctx.custom2):
        color = ctx.palette(hue + 0.5 * x / ctx.length if ctx.check1 else hue, moving=True)
        if kind == DROP:
            part *= flare(age + ctx.lag, APPEAR_MS)
        elif kind == PUDDLE:
            part *= flare(age + ctx.lag + 1, 1, DRY_MS)  # as light as the drop was
        else:
            splash.append((color, part * flare(age + ctx.lag, SPREAD_MS, DRY_MS)))
            continue
        lights.append((color, part))
    crowd = max(sum(part for _, part in splash), 1.0)  # Together they are no lighter than one.
    lights += [(color, part * faint(color) / crowd) for color, part in splash]
    return added(ctx.color2, lights)
