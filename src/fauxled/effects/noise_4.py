"""Noise 4: every pixel wanders through the palette on a way of its own, faster than in Fill Noise.

In WLED it is three times as fast, which would flash too often here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

CHANGE_MS = 900


@effect("FX_MODE_NOISE16_4", default_palette="Beech", idle=("color1",))
def noise_4(ctx: Context) -> RGB:
    """Follow noise that is smooth in time. At whole numbers, as here, neighbours are unrelated."""
    return ctx.palette(ctx.random.noise(0, ctx.x, ctx.t / CHANGE_MS))
