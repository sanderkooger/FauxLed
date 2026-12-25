"""Halloween Eyes: two eyes appear in a random place, blink now and then and are gone.

They are single pixels in one random colour of the palette. There are three pixels between them, and
fewer on a strip of less than 16.

- "Eye on time": how long they stay: five seconds at 128, and twice as long for every 64 steps.
- "Eye off time": how long they are gone: one to two seconds at 128, and twice as long likewise.
- "Overlay": leaves out the second colour behind them. WLED then shows the segment below, and as a
  strip here has none, it stays dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and WLED's pull request 3501 with
its video
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale
from fauxled.effects.strobe import FLASH_MS

ON_MS, OFF_MS = 5000, 1500
SWELL_MS = 250
BLINK_MS = 1500  # one blink in each, or none


@effect("FX_MODE_HALLOWEEN_EYES")
def halloween_eyes(ctx: Context) -> RGB:
    """Look whether the eyes are open, and whether the pixel is one of them."""
    background = BLACK if ctx.check2 else ctx.color2
    on_ms, off_ms = ON_MS * scale(ctx.intensity), OFF_MS * scale(ctx.speed)
    turn, into = divmod(ctx.strip_t, on_ms + off_ms)
    number = int(turn)
    since = into - off_ms / 3 * ctx.random(number, 0)
    if not 0 <= since < on_ms:
        return background
    apart = min(4, max(ctx.length // 4, 2), ctx.length - 1)
    first = int(ctx.random(number, 1) * (ctx.length - apart))
    if ctx.x not in (first, first + apart):
        return background
    blink, late = divmod(since, BLINK_MS)
    late -= (0.5 + 0.4 * ctx.random(number, 2, int(blink))) * BLINK_MS
    if 0 <= late < FLASH_MS and ctx.random(number, 3, int(blink)) < 0.5:
        return background
    return mix(background, ctx.palette(ctx.random(number, 4)), since / SWELL_MS)
