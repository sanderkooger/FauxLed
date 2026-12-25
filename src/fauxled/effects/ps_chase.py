"""PS Chase: lights run along the strip one after another, at even distances.

- "Speed": how fast they run.
- "Density": how close together they are, from one at a time to one pixel between two of them.
- "Size": how many pixels a light covers.
- "Hue": how much the colours of two neighbours differ. At 255 they are random.
- "Blur": how long the tail of a light is.
- "Playful": all of this slowly changes.
- "Position Color": the colour depends on the place on the strip. Otherwise every light keeps its
  own.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the look of its preview, and
what the author of the effect wrote about "Playful" in WLED's pull request 4630
"""

from collections.abc import Iterator

from fauxled.color import RGB, added
from fauxled.effect import Context, Step, effect
from fauxled.particles import STEP_MS, Particle, Particles, flare, lost, moved, size

SLOWEST, FASTER = 2.5, 0.4  # pixels per second, and strips per second on top of that
PLAY_MS = 4000  # how soon something has changed with "Playful"
APPEAR_MS = 500
SECONDS = STEP_MS / 1000


def _play(now: Context | Step, on: bool, what: int, t: float) -> float:
    """Return by how much to multiply something at the moment: from a half to one and a half."""
    return 0.5 + now.random.noise(what, t / PLAY_MS, 0) if on else 1.0


def _width(slider: int, length: int, play: float) -> float:
    return 1 + (size(slider, length) - 1) * play


def step(now: Step, particles: Particles) -> Iterator[Particle]:
    """Let the lights run, and let another one in when the last one has made room."""
    settings, length = now.settings, now.length
    speed, wide, dense, colorful = (
        _play(now, settings.check1, what, now.number * STEP_MS) for what in range(4)
    )
    v = (SLOWEST + FASTER * length) * speed
    width = _width(settings.custom1, length, wide)
    apart = width + (1 + length * (1 - settings.intensity / 255) ** 6) * dense
    edge = -(width + 1) / 2
    # The first ones fill the strip. The last one stays when it has left the strip, so that the next
    # one comes at the right distance.
    last, hue, number = length + apart if now.number == 1 else edge + apart, 0.0, 0
    for x, _, tail, age, own, kind in moved(particles, settings.custom3 * 8):
        if kind == particles[-1][5]:
            last, hue, number = x, own, kind
        elif lost((x, v, tail, age, own, kind), length, width):
            continue
        yield x, v, tail, age, own, kind
    while last - apart > edge - v * SECONDS:
        last, number = last - apart, number + 1
        if settings.custom2 == 255:
            hue = now.random(4, number)
        else:
            hue = (hue + settings.custom2 / 255 * colorful) % 1
        age = 0.0 if now.number == 1 else APPEAR_MS  # those that come in need not appear
        yield last, v, last, age, hue, number


@effect("FX_MODE_PSCHASE", default_palette="Rainbow", step=step)
def ps_chase(ctx: Context) -> RGB:
    """Add up the light."""
    play = _play(ctx, ctx.check1, 1, ctx.t)
    lights = []
    for (x, _, _, age, hue, _), part in ctx.near(
        _width(ctx.custom1, ctx.length, play), ctx.custom3 * 8
    ):
        color = ctx.palette(x / ctx.length) if ctx.check3 else ctx.palette(hue, moving=True)
        lights.append((color, part * flare(age + ctx.lag, APPEAR_MS)))
    return added(ctx.color2, lights)
