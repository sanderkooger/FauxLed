"""Sinelon Rainbow: like Sinelon, but the dot goes through the whole palette again and again.

Its trail keeps the colours that it had on its way, and fades into the third colour. In WLED it
passes the whole palette on every eight pixels. Here that takes two seconds, so that it does not
flash in all colours on a few bulbs.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its previews
"""

from fauxled.color import RGB, cover, crossfade, mix
from fauxled.effect import Context, effect
from fauxled.effects.sinelon import dot, trail

COLORS_MS = 2000


@effect("FX_MODE_SINELON_RAINBOW", default_palette="Rainbow")
def sinelon_rainbow(ctx: Context) -> RGB:
    """Lay the dot in its colour of now over the trail in that of the moment when it went by."""
    part, since = dot(ctx, ctx.x)
    left = ctx.palette((ctx.t - since) / COLORS_MS, moving=True)
    under = crossfade(ctx.color3, left, trail(ctx, since))
    # A crossfade would jump when the colour of the dot passes the opposite of what it covers.
    return cover(under, ctx.palette(ctx.t / COLORS_MS, moving=True), part, mix)
