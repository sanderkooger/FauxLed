"""Fairytwinkle: every pixel has a random colour, and now and then one dies away and comes back.

The intensity is how often: never at 0, every 7 seconds at 128 and twice as often at 255. The second
colour shows while a pixel is out.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect

TURN_MS = 3600  # in each, a pixel can die away once
OUT_MS, IN_MS = 330, 170  # how long it dies away and comes back
SHORTEST_MS, LONGEST_MS = 300, 850  # how long it is out


@effect("FX_MODE_FAIRYTWINKLE")
def fairytwinkle(ctx: Context) -> RGB:
    """Decide for each turn of the pixel whether it dies away, and when."""
    color = ctx.palette(ctx.random(0, ctx.x))
    turn, progress = divmod(ctx.t / TURN_MS + ctx.random(1, ctx.x), 1)
    if ctx.random(2, ctx.x, int(turn)) >= ctx.intensity / 256:
        return color
    back = OUT_MS + SHORTEST_MS + (LONGEST_MS - SHORTEST_MS) * ctx.random(3, ctx.x, int(turn))
    since = progress * TURN_MS - (TURN_MS - back - IN_MS) * ctx.random(4, ctx.x, int(turn))
    return crossfade(color, ctx.color2, min(since / OUT_MS, 1 - (since - back) / IN_MS))
