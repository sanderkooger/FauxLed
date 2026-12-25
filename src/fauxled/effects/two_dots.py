"""Two Dots: a dot in the first and one in the second colour run in circles, half a strip apart.

"Dot size" is the length of each: one pixel at 0, a quarter of the strip at 128 and half of it at
255. The third colour lies between them. "Overlay" leaves it out: WLED then shows the segment below,
and as a strip here has none, it stays dark. WLED also offers a palette, but its preview does not
show it, so here it does nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.rainbow_runner import covered
from fauxled.effects.scan_dual import together

LAP_MS = 1780


@effect("FX_MODE_TWO_DOTS", idle=("palette",))
def two_dots(ctx: Context) -> RGB:
    """Lay both dots over the background."""
    ring = max(ctx.length, 2)  # so that a single pixel shows one dot after the other
    size = max(ring * ctx.intensity / 512, 1)

    def part(front: float) -> float:
        behind = (front - ctx.x) % ring  # from the pixel to the front of the dot
        return covered(behind, size) + covered(behind + ring, size)

    front = ctx.t / LAP_MS * ring
    one, two = part(front), part(front + ring / 2)
    background = BLACK if ctx.check2 else ctx.color3
    # A crossfade would jump when the colour of both passes the opposite of the background's.
    return cover(background, together(ctx.color1, ctx.color2, one, two), one + two, mix)
