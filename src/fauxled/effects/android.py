"""Android: a section of the strip in the first colour runs in circles and grows and shrinks.

First its front runs ahead, then its back catches up. The second colour or a palette lies behind it.
"Width" is how long it gets: one pixel at 0, half of the strip at 128 and nearly all of it at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, cover
from fauxled.effect import Context, effect
from fauxled.effects.rainbow_runner import block

LAP_MS = 2260


@effect("FX_MODE_ANDROID")
def android(ctx: Context) -> RGB:
    """Let the front do its longer way in the first half of a lap and the back in the second."""
    grows = max(ctx.length * ctx.intensity / 256 - 1, 0.0)
    slow = (ctx.length - grows) / 2  # the way of the slower end in half a lap
    half, progress = divmod(ctx.t / LAP_MS % 1 * 2, 1)
    if half:
        back, width = slow + (slow + grows) * progress, 1 + grows * (1 - progress)
    else:
        back, width = slow * progress, 1 + grows * progress
    return cover(ctx.palette_or(ctx.color2), ctx.color1, block(ctx, back + width, width))
