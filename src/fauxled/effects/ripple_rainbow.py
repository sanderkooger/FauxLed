"""Ripple Rainbow: waves run both ways from random places, over a dim light in one colour.

This light goes through the palette all the time, once in 5.4 seconds. Each pair of waves has a
random colour of its own. "Wave #" is how many there are: at 128, every 16 pixels have one or two
at a time. In WLED they run almost six times as fast, which bulbs could not show.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the previews
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect

COLORS_MS = 5400
DIM = 0.3
APART = 16  # the pixels of a zone, about; each has waves of its own
TURN_MS = 1200  # a pair of them can set out in a zone in each
LATEST = 0.5  # in a turn, as a part of it
STEP_MS = 300  # the time in which a wave runs on by a pixel
RISE_MS, LIFE_MS = 150, 2400  # it swells and is gone
REACH = 1.5  # how far from its middle a wave glows, in pixels


@effect("FX_MODE_RIPPLE_RAINBOW", default_palette="Rainbow")
def ripple_rainbow(ctx: Context) -> RGB:
    """Lay the waves that reach the pixel over the dim light."""
    color = mix(BLACK, ctx.palette(ctx.t / COLORS_MS, moving=True), DIM)
    zones = max(round(ctx.length / APART), 1)
    size = ctx.length / zones
    far = LIFE_MS / STEP_MS + REACH
    for zone in range(max(int((ctx.x - far) / size), 0), min(int((ctx.x + far) / size) + 1, zones)):
        now = ctx.t / TURN_MS + ctx.random(zone, 0)
        for turn in range(int(now) - 2, int(now) + 1):  # those of which a wave can be left
            if ctx.random(zone, 1, turn) < 0.25 + 0.75 * ctx.intensity / 255:
                age = (now - turn - LATEST * ctx.random(zone, 2, turn)) * TURN_MS
                way = ctx.x - int((zone + ctx.random(zone, 3, turn)) * size)
                # One wave runs to the start and one to the end. At first both are at one place.
                near = sum(max(1 - abs(one - age / STEP_MS) / REACH, 0) for one in (way, -way))
                level = min(near, 1) * min(age / RISE_MS, 1 - age / LIFE_MS)
                color = mix(color, ctx.palette(ctx.random(zone, 4, turn)), level)
    return color
