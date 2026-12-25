"""Fade: the whole strip fades from the second colour to the palette and back, without a rest.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect

CYCLE_MS = 2600


@effect("FX_MODE_FADE")
def fade(ctx: Context) -> RGB:
    """Go there in the first half of each cycle and back in the second, at an even pace."""
    phase = ctx.t / CYCLE_MS % 1
    return crossfade(ctx.color2, ctx.palette(ctx.along), 1 - abs(2 * phase - 1))
