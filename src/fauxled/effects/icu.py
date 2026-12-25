"""ICU: two eyes look around: they run to a random place, rest there, blink and run on.

They are single pixels in the colours that the palette has at their places. The intensity is how
close together they are: at the two ends of the strip at 0, half a strip apart at 128 and side by
side at 255, with a pixel between them. "Overlay" leaves out the second colour behind them: WLED
then shows the segment below, and as a strip here has none, it stays dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its previews
"""

from fauxled.color import BLACK, RGB, cover
from fauxled.effect import Context, effect, scale
from fauxled.effects.scan import between
from fauxled.effects.strobe import FLASH_MS

TURN_MS = 3000  # in each, the eyes run to another place and rest there
STEP_MS = 150  # the time in which they run on by a pixel, on bulbs; about 70 in WLED
MOST = 0.6  # of a turn; if the way takes longer than that, they run faster


@effect("FX_MODE_ICU")
def icu(ctx: Context) -> RGB:
    """Look whether one of the eyes is on the pixel."""
    background = BLACK if ctx.check2 else ctx.color2
    # Half a strip at 128, and a twentieth at 192, as in WLED's previews.
    apart = round(ctx.length / (1 + scale(ctx.intensity) ** 4))
    apart = max(min(apart, ctx.length - 1), min(2, ctx.length - 1))
    turn, into = divmod(ctx.t, TURN_MS)
    before, after = (int(ctx.random(int(turn) - i) * (ctx.length - apart)) for i in (1, 0))
    run_ms = min(abs(after - before) * STEP_MS, MOST * TURN_MS)
    blink_ms = FLASH_MS * scale(ctx.speed)  # as long at any speed
    since = into - run_ms - ctx.random(int(turn), 1) * (TURN_MS - run_ms - blink_ms)
    if 0 <= since < blink_ms:
        return background
    place = before + (after - before) * into / run_ms if into < run_ms else after
    part = sum(between(ctx.x, eye, eye + 1) for eye in (place, place + apart))
    return cover(background, ctx.palette(ctx.along), part)
