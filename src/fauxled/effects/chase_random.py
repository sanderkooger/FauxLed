"""Chase Random: like Chase, but the blocks leave a trail in a new random colour on every lap.

As in Chase, the blocks fill a strip of one or two bulbs, so there the trail cannot be seen.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import floor

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect
from fauxled.effects.chase import LAP_MS, chase
from fauxled.effects.wipe_random import random_color


@effect("FX_MODE_CHASE_RANDOM", default_palette="Rainbow")
def chase_random(ctx: Context) -> RGB:
    """Change the colour behind the blocks at the moment in which they hide the whole pixel."""
    lap = floor(ctx.t / LAP_MS - (ctx.x + 1) / ctx.length)
    return chase(ctx, random_color(ctx, lap), (ctx.color1, ctx.color3), crossfade)
