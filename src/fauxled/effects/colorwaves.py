"""Colorwaves: like Pride 2015, but with a palette, there and back through its first half.

That WLED never shows the other half can be seen in its previews, with two different palettes. "Hue"
is how much the colours change along the strip: twice as much for every 64 steps.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale
from fauxled.effects.pride_2015 import SPREAD_MS, swing, waves

ROUND_MS = 1200  # the time in which the colours go there and back
MOST = 0.02  # of this way on one pixel, on a long strip and at an intensity of 128


@effect("FX_MODE_COLORWAVES", default_palette="Beech", idle=("color1",))
def colorwaves(ctx: Context) -> RGB:
    """Dim the colour of the palette that is at the pixel."""
    spread = max(MOST, 0.5 / ctx.length) * scale(ctx.intensity) * swing(ctx, SPREAD_MS)
    way = (ctx.t / ROUND_MS + ctx.x * spread) % 1
    return mix(BLACK, ctx.palette(min(way, 1 - way)), waves(ctx))
