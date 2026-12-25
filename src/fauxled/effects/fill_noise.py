"""Fill Noise: every pixel wanders softly through the palette, on a way of its own.

In WLED it takes two thirds of the time. With palettes that have many light and dark parts, such as
Ocean, its default, that would flash too often.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

CHANGE_MS = 2000


@effect("FX_MODE_FILLNOISE8", default_palette="Ocean", idle=("color1",))
def fill_noise(ctx: Context) -> RGB:
    """Follow noise that is smooth in time. At whole numbers, as here, neighbours are unrelated."""
    return ctx.palette(ctx.random.noise(0, ctx.x, ctx.t / CHANGE_MS))
