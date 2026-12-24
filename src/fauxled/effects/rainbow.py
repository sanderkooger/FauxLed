"""Rainbow: the whole palette spread along the strip and moving.

WLED does not document which way its "Size" slider works. Here it is the number of rainbows on the
strip: a quarter of one at 0, one at 128 and four at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect, scale

ROUND_MS = 1800


@effect("FX_MODE_RAINBOW_CYCLE", default_palette="Rainbow")
def rainbow(ctx: Context) -> RGB:
    """Slide the palette towards the start of the strip."""
    position = ctx.x / ctx.length * scale(ctx.intensity) + ctx.t / ROUND_MS
    return ctx.palette(position, moving=True)
