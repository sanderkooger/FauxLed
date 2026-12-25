"""Theater Rainbow: like Theater, but all lights have the same colour, which slowly changes.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.theater import light

COLORS_MS = 42_000  # the time in which the lights go through the whole palette


@effect("FX_MODE_THEATER_CHASE_RAINBOW", default_palette="Rainbow")
def theater_rainbow(ctx: Context) -> RGB:
    """Give every light the colour of this moment."""
    # A crossfade would jump when this colour passes the opposite of the second one.
    return cover(ctx.color2, ctx.palette(ctx.t / COLORS_MS, moving=True), light(ctx), mix)
