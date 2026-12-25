"""Scan Dual: like Scan, but a second block comes from the other end, and they pass each other.

The second block is in the third colour. If that is black, which it is until somebody chooses one,
or if a palette is chosen, both blocks look alike. Where they meet, the first one is on top.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB, cover, crossfade, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan import between, block_ends


def together(first: RGB, second: RGB, one: float, two: float) -> RGB:
    """Return the colour of a pixel on which two lights lie, for the amount of light of each."""
    return crossfade(first, second, two / (one + two)) if two else first


@effect("FX_MODE_DUAL_SCAN")
def scan_dual(ctx: Context) -> RGB:
    """Lay the first block over the second one, and both over the background."""
    first = ctx.palette(ctx.along)
    second = ctx.color3 if ctx.palette_is_default and ctx.color3 != BLACK else first
    start, end = block_ends(ctx)
    other_start, other_end = ctx.length - end, ctx.length - start
    one = between(ctx.x, start, end)
    hidden = between(ctx.x, max(start, other_start), min(end, other_end))
    two = between(ctx.x, other_start, other_end) - hidden
    background = BLACK if ctx.check2 else ctx.color2
    # A crossfade would jump when the colour of both passes the opposite of the background's.
    fade = crossfade if first == second else mix
    return cover(background, together(first, second, one, two), one + two, fade)
