"""Sweep Random: like Sweep, but every pass brings a new random colour, there and back.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect
from fauxled.effects.wipe import PASS_MS, reached
from fauxled.effects.wipe_random import random_color


@effect("FX_MODE_COLOR_SWEEP_RANDOM", default_palette="Rainbow")
def sweep_random(ctx: Context) -> RGB:
    """Wipe the colour of this pass over the one before, from the end in every second pass."""
    number, progress = divmod(ctx.t / PASS_MS, 1)
    x = ctx.length - 1 - ctx.x if number % 2 else ctx.x
    changed = reached(x, ctx.length, progress, 1)
    return crossfade(random_color(ctx, int(number) - 1), random_color(ctx, int(number)), changed)
