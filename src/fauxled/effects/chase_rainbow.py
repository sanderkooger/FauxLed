"""Chase Rainbow: like Chase, but over a background that goes through the rainbow.

The whole background has the same colour at a time. As in WLED's preview, the second colour leads
here and the first one follows.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, mix
from fauxled.effect import Context, effect
from fauxled.effects.chase import chase

COLORS_MS = 1500  # the time in which the background goes through the whole palette


@effect("FX_MODE_CHASE_RAINBOW", default_palette="Rainbow")
def chase_rainbow(ctx: Context) -> RGB:
    """Let the blocks run over the colour of this moment."""
    # A crossfade would jump when this colour passes the opposite of the colour of a block.
    background = ctx.palette(ctx.t / COLORS_MS, moving=True)
    return chase(ctx, background, (ctx.color2, ctx.color1), mix)
