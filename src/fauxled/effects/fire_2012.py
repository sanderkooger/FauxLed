"""Fire 2012: a fire burns at the start of the strip, and its flames rise and cool on their way.

- "Cooling": how fast they cool. The higher it is, the lower the flames are.
- "Spark rate" and "Boost": how hot the fire is. WLED does not document the second one.

WLED also has a "2D Blur", which is for a matrix only, so here it does nothing. A pixel shows how
hot the fire was when the flame that reaches it set out. In WLED it flickers more than twice as
fast. With many palettes, Lava among them, that would flash too often here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the previews
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

RISE_MS = 2400  # the time in which a flame gets to the end of the strip
CHANGE_MS = 450  # the time in which the fire changes
CHANGE = 1.5  # how much a flame changes on its way; flames that differ by 2 are unrelated
FLICKER = 0.3  # how much hotter or cooler than usual the fire can be


@effect("FX_MODE_FIRE_2012", default_palette="Fire", idle=("custom2",))
def fire_2012(ctx: Context) -> RGB:
    """Look up the heat in the palette, from black at 0 to white at 1."""
    height = ctx.x / ctx.length
    set_out = ctx.t - height * RISE_MS
    heat = 0.3 + 0.6 * ctx.intensity / 255 + 0.15 * ctx.custom3 / 31
    heat += FLICKER * (2 * ctx.random.noise(0, CHANGE * height, set_out / CHANGE_MS) - 1)
    return ctx.palette(heat - (0.5 + ctx.speed / 256) * height)
