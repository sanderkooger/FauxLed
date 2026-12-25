"""Solid Pattern Tri: a pattern that stands still, with the same number of pixels in three colours.

"Size" is this number: 1 at 0, 5 at 128 and 8 at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the look of its preview, and
WLED's issue 2540, where two more sizes are named
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect


@effect("FX_MODE_TRI_STATIC_PATTERN")
def solid_pattern_tri(ctx: Context) -> RGB:
    """Look up where in the pattern the pixel is."""
    size = 1 + ctx.intensity // 32
    return (ctx.color1, ctx.color2, ctx.color3)[ctx.x // size % 3]
