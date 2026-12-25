"""Popcorn: kernels pop up from the start of the strip at uneven times, and fall back.

They fly to 60 to 100 % of the strip, and each has a random colour of the palette. The intensity is
how many there are: one every six seconds at 0, and one every second and a half at 255. In WLED four
times as many are in the air, which would flash too often here.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a
strip here has none, it stays dark. WLED also offers a third colour, but nothing shows what for, so
here it does nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the previews
"""

from math import sqrt

from fauxled.color import BLACK, RGB, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan import between

TURN_MS = 1500  # in each, one kernel pops or none
LATEST = 0.25  # in a turn, as a part of it
FLIGHT_MS = 2400  # to the end of the strip and back
LOWEST = 0.6


@effect("FX_MODE_POPCORN", idle=("color3",))
def popcorn(ctx: Context) -> RGB:
    """Lay the kernels that are in the air over the second colour."""
    color = BLACK if ctx.check2 else ctx.color2
    chance = 1 - 0.75 * (1 - ctx.intensity / 255) ** 2
    turn = int(ctx.t // TURN_MS)
    for kernel in range(turn - 2, turn + 1):  # those that can still be in the air
        if ctx.random(kernel, 0) < chance:
            time = (ctx.t - (kernel + LATEST * ctx.random(kernel, 1)) * TURN_MS) / FLIGHT_MS
            flight = sqrt(LOWEST + (1 - LOWEST) * ctx.random(kernel, 2))
            if 0 <= time < flight:
                # It comes from the pixel before the first one, so that it does not appear at once.
                place = 4 * time * (flight - time) * ctx.length - 1
                own = ctx.palette(ctx.random(kernel, 3))
                color = cover(color, own, between(ctx.x, place, place + 1), mix)
    return color
