"""Chunchun: birds fly to the end of the strip and back, one behind the other, and turn softly.

"Gap size" is the time between two birds: 0.9 seconds at 0, hardly more at 128, and as much as
spreads them evenly over the whole way there and back at 255. With a palette, each bird has a colour
of its own. On 100 pixels, WLED's preview has 13 birds that are much closer together. Here there are
three, or two on a short strip, because more of them would flash too often when they fly by.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's pull request 1804 about
short and long strips, and the timing of the preview
"""

from math import cos, tau

from fauxled.color import RGB, cover, mix
from fauxled.effect import Context, effect

ROUND_MS = 4930  # there and back
GAP_MS = 900


@effect("FX_MODE_CHUNCHUN")
def chunchun(ctx: Context) -> RGB:
    """Lay the birds over the second colour."""
    birds = 3 if ctx.length > 8 else 2
    gap = GAP_MS + (ROUND_MS / birds - GAP_MS) * (ctx.intensity / 255) ** 2
    color = ctx.color2
    for bird in range(birds):
        way = 0.5 - 0.5 * cos(tau * (ctx.t - bird * gap) / ROUND_MS)
        part = 1 - abs(way * (ctx.length - 1) - ctx.x)
        color = cover(color, ctx.palette(bird / birds, moving=True), part, mix)
    return color
