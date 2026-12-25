"""Dancing Shadows: spotlights wander over the dark strip, both ways, each at a pace of its own.

They have random colours of the palette and random widths, up to a quarter of the strip or ten
pixels. Some are dotted, so that only every second pixel in them is lit. "# of shadows" is how many
spotlights there are: one at 0, and one more for every six pixels at 128, or two for every six at
255. A short strip has at least two and four more.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, what the author of the effect
wrote about it in WLED's pull requests 1108 and 3142, and the look of its preview
"""

from fauxled.color import BLACK, RGB, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan import between

FASTEST_MS, SLOWEST_MS = 5000, 14_000  # from one end of the strip to the other
WIDEST = 10  # pixels, on a strip that is long enough
DOTTED = 0.4  # how many of them, as a part of all


@effect("FX_MODE_DANCING_SHADOWS", default_palette="Party", idle=("color1",))
def dancing_shadows(ctx: Context) -> RGB:
    """Lay the spotlights over each other."""
    color = BLACK
    for spot in range(1 + round(max(ctx.length / 6, 2) * ctx.intensity / 128)):
        pass_ms = FASTEST_MS + (SLOWEST_MS - FASTEST_MS) * ctx.random(spot, 0)
        turn, way = divmod(ctx.t / pass_ms + ctx.random(spot, 1), 1)
        # On each pass it is another one.
        side, size, look, tone = (ctx.random(spot, 2 + key, int(turn)) for key in range(4))
        width = 1 + int(size * min(ctx.length / 4, WIDEST))
        start = (way if side < 0.5 else 1 - way) * (ctx.length + width) - width
        if look < DOTTED:
            part = sum(between(ctx.x, start + dot, start + dot + 1) for dot in range(0, width, 2))
        else:
            part = between(ctx.x, start, start + width)
        color = cover(color, ctx.palette(tone), part, mix)
    return color
