"""Traffic Light: red, yellow and green lamps along the strip go through the signals of a crossing.

Red is followed by red with yellow, by green, and by yellow. "US style" leaves out red with yellow:
the higher it is, the shorter that lasts, and at 255 it is gone. Lamps that are off show the second
colour or a palette. A strip of one or two bulbs lacks some of the lamps, so there every bulb shows
a lamp that is on.

WLED's preview is too short for a whole round. It shows red with yellow for 2.4 seconds, and green
for the other 11. Here red is as long as green, and yellow as long as red with yellow at 128.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

LONG_MS = 12_000  # red and green
SHORT_MS = 2500  # yellow
BOTH_MS = 5000  # red with yellow, at most
LAMPS = RED, YELLOW, GREEN = RGB(255, 0, 0), RGB(255, 200, 0), RGB(0, 255, 0)


@effect("FX_MODE_TRAFFIC_LIGHT")
def traffic_light(ctx: Context) -> RGB:
    """Find the signal of this moment, and whether it needs the lamp of this pixel."""
    red_ends = LONG_MS + BOTH_MS * (1 - ctx.intensity / 255)
    time = ctx.t % (red_ends + LONG_MS + SHORT_MS)
    if time < LONG_MS:
        on = [RED]
    elif time < red_ends:
        on = [RED, YELLOW]
    elif time < red_ends + LONG_MS:
        on = [GREEN]
    else:
        on = [YELLOW]
    lamp = LAMPS[ctx.x % 3] if ctx.length > 2 else on[ctx.x % len(on)]
    return lamp if lamp in on else ctx.palette_or(ctx.color2)
