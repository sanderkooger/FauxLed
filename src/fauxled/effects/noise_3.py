"""Noise 3: small, soft shapes in the colours of the palette change quickly, but do not move.

The strip shows about six of them side by side. With the palette Fire, which WLED presets, they look
like embers. In WLED they change more than twice as fast, which bulbs could hardly show.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

SIZE = 0.16  # of a shape, as a part of the strip
CHANGE_MS = 600


@effect("FX_MODE_NOISE16_3", default_palette="Fire", idle=("color1",))
def noise_3(ctx: Context) -> RGB:
    """Look at smooth noise that changes with time."""
    return ctx.palette(ctx.random.noise(0, ctx.x / max(SIZE * ctx.length, 1), ctx.t / CHANGE_MS))
