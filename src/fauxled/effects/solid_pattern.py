"""Solid Pattern: a pattern that stands still, with some pixels in one colour and some in another.

"Fg size" and "Bg size" are how many pixels in a row have the first and the second colour: one at 0,
and one more for each step of the slider. Both start at 128, so on fewer than 130 pixels only the
first colour can be seen until "Fg size" is turned down. A palette takes its place.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect


@effect("FX_MODE_STATIC_PATTERN")
def solid_pattern(ctx: Context) -> RGB:
    """Look up where in the pattern the pixel is."""
    front, back = ctx.speed + 1, ctx.intensity + 1
    return ctx.palette(ctx.along) if ctx.x % (front + back) < front else ctx.color2
