"""Perlin Move: dots drift over the strip, as softly and as unforeseeably as smooth noise.

- "# of pixels" is how many there are: one at 0, and one more for every 11 pixels of the strip at
  128, or for every 5 or 6 at 255.
- "Fade rate" is how soon their trail is gone: a quarter of a second at 128, twice as fast for every
  32 steps up, and half as fast for every 32 steps down.

In WLED's preview they are three times as slow. On a few bulbs, hardly anything would move then.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, cover
from fauxled.effect import Context, effect, scale

CHANGE_MS = 20_000  # the time after which a dot can be anywhere
REACH = 1.2  # more than the strip, because noise seldom gets near its limits
TRAIL_MS = 250
STEPS = 4  # in which a trail gets darker


@effect("FX_MODE_PERLINMOVE")
def perlin_move(ctx: Context) -> RGB:
    """Look for the nearest dot, and for the places that the dots have left lately."""
    step = TRAIL_MS / STEPS * scale(ctx.speed) * scale(256 - ctx.custom1) ** 2
    longest = 1.5 * REACH * ctx.length * STEPS * step / CHANGE_MS  # trail that a dot can have
    light = 0.0
    for dot in range(1 + round(ctx.length * ctx.intensity / 1400)):
        place = _place(ctx, dot, ctx.t)
        light = max(light, 1 - abs(place - ctx.x))
        if abs(place - ctx.x) > longest + 1:
            continue
        places = [place, *(_place(ctx, dot, ctx.t - age * step) for age in range(1, STEPS + 1))]
        for age in range(STEPS):
            low, high = sorted(places[age : age + 2])
            covered = 1 - max(low - ctx.x, ctx.x - high, 0.0)
            light = max(light, covered * (1 - (age + 1) / (STEPS + 1)) ** 2)
    return cover(ctx.color2, ctx.palette(ctx.along), light)


def _place(ctx: Context, dot: int, t: float) -> float:
    moment = t / CHANGE_MS + dot * 0.618  # so that they do not all turn round together
    way = 0.5 + REACH * (ctx.random.noise(dot, 0, moment) - 0.5)
    return min(max(way, 0.0), 1.0) * (ctx.length - 1)
