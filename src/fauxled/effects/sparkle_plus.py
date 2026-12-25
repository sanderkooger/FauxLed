"""Sparkle+: like Sparkle Dark, but many random pixels flash together.

They are 27 of 100 pixels on average, as in WLED's preview, and at least one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB
from fauxled.effect import Context, effect
from fauxled.effects.sparkle_dark import chosen, flash

SHARE = 0.27


@effect("FX_MODE_HYPER_SPARKLE")
def sparkle_plus(ctx: Context) -> RGB:
    """Let the pixel of Sparkle Dark flash, and each of the others with a chance of its own."""
    number = flash(ctx)
    if number is not None:
        chance = SHARE - 1 / ctx.length  # the chosen one is a part of the share
        if chosen(ctx, number) or ctx.random(number, 3, ctx.x) < chance:
            return ctx.color2
    return BLACK if ctx.check2 else ctx.palette(ctx.along)
