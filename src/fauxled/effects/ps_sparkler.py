"""PS Sparkler: sparklers run along the strip and leave sparks behind that flare up and die down.

Only the sparks can be seen. A sparkler that is fast enough seems to throw them anywhere.

- "Move": how fast the sparklers run. At 0 they stay where they are.
- "Intensity": how soon a spark has faded, from three seconds to a fifth of one.
- "Saturation": how much of the colour of the palette a spark has. At 0 they are white.
- "Blur": how long the tail of a spark is that slides.
- "Sparklers": how many there are. The more there are, the more sparks fly.
- "Slide": the sparks slide to one side or the other until they have lost their speed.
- "Bounce": the sparklers turn round at the ends of the strip, and so do the sparks. Otherwise the
  sparklers begin again at the other end.
- "Large": the sparks are wider: two pixels, and up to five on a long strip.

A short strip flashes as a whole when a spark does. So there are fewer of them the shorter it is.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the look of its preview, and
WLED's pull request 4506 about the effects that it can replace, such as Sparkle and Glitter
"""

from collections.abc import Iterator
from math import copysign

from fauxled.color import RGB, WHITE, added, mix
from fauxled.effect import Context, Step, effect, scale
from fauxled.particles import STEP_MS, Particle, Particles, bounced, flare, lost, moved

SPARK = 0  # The sparklers have the numbers below it.
FASTEST = 2.5  # how fast a sparkler is at most, in strips per second
SLIDE = 0.4  # how fast a spark is at first, too
BRAKE_MS = 500
SPARK_MS = 440  # from one spark to the next with all sparklers, on up to ten pixels
LIFE_MS, APPEAR_MS = 800, 75


def _width(length: int, large: bool) -> float:
    return min(max(length / 12, 2.0), 5.0) if large else 1.0


def step(now: Step, particles: Particles) -> Iterator[Particle]:
    """Let the sparklers run and the sparks fade, and light a new spark now and then."""
    settings, length = now.settings, now.length
    pace = FASTEST * (settings.speed / 255) ** 2 * length
    life_ms = LIFE_MS / scale(settings.intensity)
    keeps, width = 1 - STEP_MS / BRAKE_MS, _width(length, settings.check3)
    many = max(settings.custom3, 1)
    sparklers = []
    for x, v, tail, age, hue, kind in moved(particles, settings.custom2):
        if settings.check2:
            v = bounced(x, v, 0, length - 1)
        if kind < SPARK:
            place = x if settings.check2 else x % length
            sparklers.append((place, copysign(pace, v), place, 0.0, hue, kind))
        elif age < life_ms and not lost((x, v, tail, age, hue, kind), length, width):
            yield x, v * keeps, tail, age, hue, kind
    for number in range(len(sparklers), many):
        place = now.random(0, number) * length
        way = 1.0 if now.random(1, number) < 0.5 else -1.0
        sparklers.append((place, way * pace, place, 0.0, 0.0, SPARK - 1 - number))
    yield from sparklers[:many]

    if now.due(SPARK_MS * (32 / (1 + settings.custom3)) ** 0.5 / max(length / 10, 1)):
        x = sparklers[int(now.random(2, now.number) * many)][0]
        x = float(min(max(round(x), 0), length - 1))  # right on a pixel, so that it is crisp
        v = SLIDE * (2 * now.random(3, now.number) - 1) * length if settings.check1 else 0.0
        yield x, v, x, 0.0, now.random(4, now.number), SPARK


@effect("FX_MODE_PSSPARKLER", default_palette="Party", step=step)
def ps_sparkler(ctx: Context) -> RGB:
    """Add up the light of the sparks."""
    life_ms = LIFE_MS / scale(ctx.intensity)
    lights = []
    for (_, _, _, age, hue, kind), part in ctx.near(_width(ctx.length, ctx.check3), ctx.custom2):
        if kind == SPARK:
            color = mix(WHITE, ctx.palette(hue, moving=True), ctx.custom1 / 255)
            lights.append((color, part * flare(age + ctx.lag, APPEAR_MS, life_ms)))
    return added(ctx.color2, lights)
