"""Sinelon Dual: like Sinelon, but a second dot swings the other way, and they pass in the middle.

The second dot has the third colour, also if a palette is chosen. It looks like the first one while
that is black, as it is until somebody chooses one. Where they meet, the first one is on top, and a
pixel keeps the trail of the dot that went by last.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its previews
"""

from fauxled.color import BLACK, RGB, cover, crossfade, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan_dual import together
from fauxled.effects.sinelon import dot, trail


@effect("FX_MODE_SINELON_DUAL")
def sinelon_dual(ctx: Context) -> RGB:
    """Share the light of the pixel between the two dots, and lay it over the second colour."""
    first = ctx.palette(ctx.along)
    second = first if ctx.color3 == BLACK else ctx.color3
    part, since = dot(ctx, ctx.x)
    other_part, other_since = dot(ctx, max(ctx.length - 1, 1) - ctx.x)
    one, two = part, (1 - part) * other_part
    part = one + two
    left = (1 - part) * trail(ctx, min(since, other_since))
    if since > other_since:
        two += left
    else:
        one += left
    # A crossfade would jump when the colour of both passes the opposite of the background's.
    fade = crossfade if first == second else mix
    color = together(first, second, one, two)
    return cover(fade(ctx.color2, color, trail(ctx, min(since, other_since))), color, part, fade)
