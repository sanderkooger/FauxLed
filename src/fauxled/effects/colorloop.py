"""Colorloop: the whole strip goes through the colours of the rainbow, or of a palette.

"Saturation" makes them paler: white at 0, and the full colours from 128 on, as in WLED's preview.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, WHITE, mix
from fauxled.effect import Context, effect

LOOP_MS = 1970


@effect("FX_MODE_RAINBOW", default_palette="Rainbow")
def colorloop(ctx: Context) -> RGB:
    """Show one place of the palette after the other."""
    return mix(WHITE, ctx.palette(ctx.t / LOOP_MS, moving=True), ctx.intensity / 128)
