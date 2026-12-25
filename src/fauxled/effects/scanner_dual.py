"""Scanner Dual: like Scanner with "Dual", so two dots start at both ends and pass each other.

The second dot has the third colour, also if a palette is chosen. Where they meet, the first one is
on top. WLED offers the checkbox "Dual" here too, but it has nothing left to add.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.scanner import dots


@effect("FX_MODE_DUAL_LARSON_SCANNER", idle=("check1",))
def scanner_dual(ctx: Context) -> RGB:
    """Draw both dots in any case."""
    return dots(ctx, dual=True)
