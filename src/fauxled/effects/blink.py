"""Blink: the strip switches between the palette and the second colour, without fading.

"Duty cycle" is the part of the time in which the palette shows: never at 0, half at 128.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

CYCLE_MS = 2600


@effect("FX_MODE_BLINK")
def blink(ctx: Context) -> RGB:
    """Show the palette in the first part of each cycle and the second colour in the rest."""
    on = ctx.t / CYCLE_MS % 1 < ctx.intensity / 256
    return ctx.palette(ctx.along) if on else ctx.color2
