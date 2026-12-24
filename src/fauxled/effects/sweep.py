"""Sweep: like Wipe, but every second pass goes back from the end to the start.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect
from fauxled.effects.wipe import PASS_MS, edge, reached


@effect("FX_MODE_COLOR_SWEEP")
def sweep(ctx: Context) -> RGB:
    """Wipe the palette on while going there and off while coming back."""
    number, progress = divmod(ctx.t / PASS_MS, 1)
    back = number % 2
    x = ctx.length - 1 - ctx.x if back else ctx.x
    changed = reached(x, ctx.length, progress, edge(ctx.intensity))
    return crossfade(ctx.color2, ctx.palette(ctx.along), 1 - changed if back else changed)
