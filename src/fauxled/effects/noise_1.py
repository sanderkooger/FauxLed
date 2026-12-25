"""Noise 1: large, soft shapes in the colours of the palette change quickly and sway.

The strip shows two or three of them side by side. In WLED they change nearly twice as fast, which
would flash too often here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import sin, tau

from fauxled.color import RGB
from fauxled.effect import Context, effect

SIZE = 0.38  # of a shape, as a part of the strip
CHANGE_MS = 1400
SWAY_MS = 8000  # the time in which the shapes go there and back
SWAY = 0.7  # how far they go to each side, in shapes


@effect("FX_MODE_NOISE16_1", default_palette="Pastel", idle=("color1",))
def noise_1(ctx: Context) -> RGB:
    """Look at a place of smooth noise that swings along the strip."""
    sway = SWAY * sin(tau * ctx.t / SWAY_MS)
    place = ctx.x / max(SIZE * ctx.length, 1) + sway
    return ctx.palette(ctx.random.noise(0, place, ctx.t / CHANGE_MS))
