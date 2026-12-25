"""Sparkle Dark: a strip that shows the palette, on which random pixels go dark for a moment.

It flashes in the second colour, which is black until somebody chooses one. WLED does not document
the intensity. Here it is how often a pixel flashes: never at 0, every 2.6 seconds at 128, as in
WLED's preview, and every 1.3 seconds at 255. "Overlay" leaves out the palette. WLED then shows the
segment below, and as a strip here has none, the other pixels stay dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB
from fauxled.effect import Context, effect, scale
from fauxled.effects.strobe import FLASH_MS

TURN_MS = 1300  # each has one flash at most


def flash(ctx: Context) -> int | None:
    """Return the number of the flash that is on right now, or None."""
    turn, into = divmod(ctx.t, TURN_MS)
    number, lasts = int(turn), FLASH_MS * scale(ctx.speed)  # it is as long at any speed
    # The first turn has none, because the strip is still fading over to the effect.
    if number == 0 or ctx.random(number, 0) >= ctx.intensity / 255:
        return None
    start = ctx.random(number, 1) * (TURN_MS - lasts)
    return number if start <= into < start + lasts else None


def chosen(ctx: Context, number: int) -> bool:
    """Return whether this is the pixel that is picked for a flash."""
    return ctx.x == int(ctx.random(number, 2) * ctx.length)


@effect("FX_MODE_FLASH_SPARKLE")
def sparkle_dark(ctx: Context) -> RGB:
    """Look whether a flash is on, and whether it is on this pixel."""
    number = flash(ctx)
    if number is not None and chosen(ctx, number):
        return ctx.color2
    return BLACK if ctx.check2 else ctx.palette(ctx.along)
