"""Noise 2: small, soft shapes in the colours of the palette run to the start of the strip.

Eight of them lie side by side, or fewer on a strip with fewer pixels. They change so slowly that
each can be followed on its way. In WLED they are nearly twice as fast, which would flash too often
here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

SIZE = 0.12  # of a shape, as a part of the strip
STEP_MS = 500  # the time in which a shape moves on by its size
CHANGE_MS = 8000


@effect("FX_MODE_NOISE16_2", default_palette="Yelblu", idle=("color1",))
def noise_2(ctx: Context) -> RGB:
    """Look at smooth noise that moves along the strip."""
    place = ctx.x / max(SIZE * ctx.length, 1) + ctx.t / STEP_MS
    return ctx.palette(ctx.random.noise(0, place, ctx.t / CHANGE_MS))
