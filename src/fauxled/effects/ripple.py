"""Ripple: as if drops fell into water, waves run both ways from random places, and fade.

- "Wave #": how many there are. At 128, every 16 pixels have one or two at a time.
- "Blur": how wide they are: three pixels at 0, and one more for every 32 steps.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a
strip here has none, it stays dark. In WLED the waves run ten times as fast, which bulbs could not
show.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its previews
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect

APART = 16  # the pixels of a zone, about; each has drops of its own
TURN_MS = 1200  # one drop can fall into a zone in each
LATEST = 0.5  # in a turn, as a part of it
STEP_MS = 300  # the time in which a wave runs on by a pixel
RISE_MS, LIFE_MS = 150, 2400  # it swells and is gone


@effect("FX_MODE_RIPPLE", default_palette="Party")
def ripple(ctx: Context) -> RGB:
    """Lay the waves that reach the pixel over the background."""
    color = BLACK if ctx.check2 else ctx.color2
    zones = max(round(ctx.length / APART), 1)
    size = ctx.length / zones
    reach = 1.5 + ctx.custom1 / 64  # how far a wave glows to each side, in pixels
    far = LIFE_MS / STEP_MS + reach
    for zone in range(max(int((ctx.x - far) / size), 0), min(int((ctx.x + far) / size) + 1, zones)):
        now = ctx.t / TURN_MS + ctx.random(zone, 0)
        for turn in range(int(now) - 2, int(now) + 1):  # those of which a wave can be left
            if ctx.random(zone, 1, turn) < 0.25 + 0.75 * ctx.intensity / 255:
                age = (now - turn - LATEST * ctx.random(zone, 2, turn)) * TURN_MS
                way = ctx.x - int((zone + ctx.random(zone, 3, turn)) * size)
                # One wave runs to the start and one to the end. At first both are at one place.
                near = sum(max(1 - abs(one - age / STEP_MS) / reach, 0) for one in (way, -way))
                level = min(near, 1) * min(age / RISE_MS, 1 - age / LIFE_MS)
                if level > 0:
                    color = mix(color, ctx.palette(ctx.random(zone, 4, turn)), level)
    return color
