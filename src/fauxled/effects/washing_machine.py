"""Washing Machine: the palette spins to the end of the strip, slows down, rests and spins back.

It lies there and back again, so that it goes on without a seam. The intensity is how wide that is:
8 pixels at 0, 16 at 128 and 32 at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the preview
"""

from math import cos, tau

from fauxled.color import RGB
from fauxled.effect import Context, effect

SPIN_MS = 6500
REST_MS = 5200
ROUNDS = 4  # how often the palette passes in a spin, there and back
WIDTH = 8  # of the palette there and back, at least, in pixels


@effect("FX_MODE_WASHING_MACHINE", default_palette="Party")
def washing_machine(ctx: Context) -> RGB:
    """Ease the palette into each spin and out of it."""
    spin, into = divmod(ctx.t, SPIN_MS + REST_MS)
    part = min(into / SPIN_MS, 1.0)
    way = part * part * (3 - 2 * part)
    turned = ROUNDS * (1 - way if spin % 2 else way)
    swing = cos(tau * (ctx.x / (WIDTH * 2 ** (ctx.intensity / 128)) - turned))
    return ctx.palette(0.5 - 0.5 * swing)
