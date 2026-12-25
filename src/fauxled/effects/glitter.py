"""Glitter: a rainbow or another palette moves to the end, and random pixels sparkle white over it.

The intensity is how often it sparkles: never at 0, 1.25 times a second at 128 and twice as often at
255. On a long strip, several pixels do so at once, one for every 20. The sparkles have the third
colour, but are white while that is black, which it is until somebody chooses one. "Overlay" leaves
out the palette. WLED then shows the segment below, and as a strip here has none, it stays dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB, WHITE
from fauxled.effect import Context, effect
from fauxled.effects.strobe import FLASH_MS

ROUND_MS = 4000  # the time in which the palette goes once along the strip
TURN_MS = 400  # each has one sparkle at most
LATEST_MS = 150  # in a turn; so there are never four in a second
EVERY = 20  # pixels


def sparkling(ctx: Context, background: RGB) -> RGB:
    """Return the colour of a pixel that sparkles now and then, and has a background in between."""
    turn, into = divmod(ctx.strip_t, TURN_MS)
    number = int(turn)
    if ctx.random(number, 0) >= ctx.intensity / 255:
        return background
    if not 0 <= into - LATEST_MS * ctx.random(number, 1) < FLASH_MS:
        return background
    many = max(round(ctx.length / EVERY), 1)
    if all(ctx.x != int(ctx.random(number, 2, i) * ctx.length) for i in range(many)):
        return background
    return WHITE if ctx.color3 == BLACK else ctx.color3


@effect("FX_MODE_GLITTER", default_palette="Rainbow")
def glitter(ctx: Context) -> RGB:
    """Lay the sparkles over the palette."""
    place = ctx.x / ctx.length - ctx.t / ROUND_MS
    return sparkling(ctx, BLACK if ctx.check2 else ctx.palette(place, moving=True))
