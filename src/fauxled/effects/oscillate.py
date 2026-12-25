"""Oscillate: three areas in the three colours swing between the ends of the strip.

Each covers a quarter of the strip and turns round when its middle is at an end. The one in the
second colour moves twice as fast as the others. Where they touch, their colours are mixed evenly.
An area without a colour, which is black, is left out. WLED also offers an intensity and a palette,
but its previews show neither, so here they do nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan import between

STEP_MS = 270  # the time in which the slow areas move on by a pixel
AREAS = (0.125, 1), (0.625, 2), (0.25, 1)  # where each begins on its way there and back, its pace


@effect("FX_MODE_OSCILLATE", idle=("intensity", "palette"))
def oscillate(ctx: Context) -> RGB:
    """Mix the colours of the areas by how much of the pixel each of them covers."""
    length = max(ctx.length, 4)  # so that an area is at least one pixel wide
    color, parts = BLACK, 0.0
    for (start, pace), own in zip(AREAS, (ctx.color1, ctx.color2, ctx.color3), strict=True):
        way = start + pace * ctx.t / STEP_MS / length / 2
        middle = (1 - abs(way * 2 % 2 - 1)) * length  # to the end and back
        part = between(ctx.x, middle - length / 8, middle + length / 8)
        if part and own != BLACK:
            parts += part
            color = mix(color, own, part / parts)
    return cover(BLACK, color, parts, mix)
