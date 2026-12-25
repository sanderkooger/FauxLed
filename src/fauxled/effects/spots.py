"""Spots: soft spots of light at even distances, which do not move.

- "Spread": how far apart they are: 4 pixels at 0, 16 at 128 and 64 at 255. There is at least one.
- "Width": how far a spot reaches: only its middle is lit at 0, half of the way to the next spot at
  128, and all of it at 255.
- "Overlay": leaves out the second colour between them. WLED then shows the segment below, and as a
  strip here has none, it stays dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the look of the previews
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale

APART = 16


def zone(ctx: Context, apart: float) -> tuple[float, int]:
    """Return the length of the zone that each spot has for itself, and how far its middle is."""
    length = ctx.length / max(round(ctx.length / apart), 1)
    number = int((ctx.x + 0.5) / length)
    return length, abs(ctx.x - int((number + 0.5) * length))


def light(ctx: Context, distance: int, reach: float) -> RGB:
    """Return the colour of a pixel at this distance from the middle of a spot, in pixels."""
    background = BLACK if ctx.check2 else ctx.color2
    return mix(background, ctx.palette(ctx.along), 1 - distance / reach)


@effect("FX_MODE_SPOTS")
def spots(ctx: Context) -> RGB:
    """Let the light fall evenly from the middle of a spot to its edge."""
    length, distance = zone(ctx, APART * scale(ctx.speed))
    return light(ctx, distance, max(length * ctx.intensity / 512, 1))
