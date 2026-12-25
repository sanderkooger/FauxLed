"""Twinklefox: every pixel swells and dies away in a rhythm of its own, each time in another colour.

- "Twinkle rate": in how many of its turns a pixel lights up, from none at 0 to nearly all at 255.
- "Cool": WLED does not document it. Here a twinkle is redder the darker it is, like a light bulb.

The background is a dim glow of the second colour, as in WLED's preview.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect

SHORTEST_MS, LONGEST_MS = 900, 2600  # the turns of the fastest and the slowest pixel
RISE = 1 / 3  # the part of a turn in which a twinkle swells
DIM = 0.18  # how light the background is: like a 16th of the second colour's 8-bit values
EMBER = RGB(255, 40, 0)


def glow(ctx: Context, color: RGB, level: float) -> RGB:
    """Return the colour of a twinkle that is so light, 0-1, over the background."""
    if ctx.check1:
        color = mix(EMBER, color, level)
    return mix(mix(BLACK, ctx.color2, DIM), color, level)


@effect("FX_MODE_TWINKLEFOX")
def twinklefox(ctx: Context) -> RGB:
    """Decide for each turn of the pixel whether it lights up, and in which colour."""
    turn_ms = SHORTEST_MS + (LONGEST_MS - SHORTEST_MS) * ctx.random(0, ctx.x)
    turn, phase = divmod(ctx.t / turn_ms + ctx.random(1, ctx.x), 1)
    color = ctx.palette(ctx.random(3, ctx.x, int(turn)))
    if ctx.random(2, ctx.x, int(turn)) >= ctx.intensity / 256:
        return glow(ctx, color, 0)
    return glow(ctx, color, phase / RISE if phase < RISE else (1 - phase) / (1 - RISE))
