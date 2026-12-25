"""Twinklecat: like Twinklefox, but a twinkle lights up at once and then dies away slowly.

With "Reverse" it swells slowly and goes out at once. "Twinkle rate" is how often a pixel lights up:
never at 0, every five seconds at 128 and every 2.4 seconds at 255. On a strip of six to nine
pixels, each of them waits a little longer, as in Colortwinkles, so that less flashes.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's issue 3738 about
"Reverse", and the timing of the preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.colortwinkles import lit
from fauxled.effects.twinklefox import glow

SHORTEST_MS, LONGEST_MS = 1100, 3400  # how long the twinkles of a pixel take; each has its own time


@effect("FX_MODE_TWINKLECAT")
def twinklecat(ctx: Context) -> RGB:
    """Find the last twinkle of the pixel, or the next one if time runs backwards."""
    life = LONGEST_MS / (1 + (LONGEST_MS / SHORTEST_MS - 1) * ctx.random(0, ctx.x))
    chance = ctx.intensity / 255
    if ctx.check2:
        moment, own = [*lit(ctx, chance, ctx.t, ctx.t + life), (ctx.t + life, 0.0)][0]
    else:
        moment, own = [(ctx.t - life, 0.0), *lit(ctx, chance, ctx.t - life, ctx.t)][-1]
    return glow(ctx, ctx.palette(own), 1 - abs(ctx.t - moment) / life)
