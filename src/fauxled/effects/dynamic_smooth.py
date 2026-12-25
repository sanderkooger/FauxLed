"""Dynamic Smooth: like Dynamic, but the pixels fade over to their new colours.

It is what Dynamic does with its option "Smooth". The intensity is how many pixels change at a time.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.dynamic import changing


@effect("FX_MODE_DYNAMIC_SMOOTH", default_palette="Rainbow")
def dynamic_smooth(ctx: Context) -> RGB:
    """Fade in any case."""
    return changing(ctx, smooth=True)
