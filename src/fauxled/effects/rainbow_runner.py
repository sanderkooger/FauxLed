"""Rainbow Runner: a block that changes colour runs in circles over a strip in the first colour.

"Size" is the width of the block, from one pixel at 0 to one more than half the strip at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, mix
from fauxled.effect import Context, effect

LAP_MS = 1800
COLORS_MS = 1450  # the time in which the block goes through the whole palette


def covered(behind: float, width: float) -> float:
    """Return which part of a pixel lies in a block whose front is this far past its start."""
    return min(behind, 1.0) - min(max(behind - width, 0.0), 1.0)


def block(ctx: Context, front: float, width: float) -> float:
    """Return which part of the pixel lies in a block that runs in circles, wherever its front is.

    Both are in pixels. ``width`` is at most the length of the strip.
    """
    behind = (front - ctx.x) % ctx.length  # from the pixel to the front
    # On a short strip the front can reach a pixel that the tail has not left yet.
    return covered(behind, width) + covered(behind + ctx.length, width)


@effect("FX_MODE_CHASE_RAINBOW_WHITE", default_palette="Rainbow")
def rainbow_runner(ctx: Context) -> RGB:
    """Mix in the colour of the block for the part of the pixel that it covers."""
    width = min(1 + ctx.length * ctx.intensity / 512, ctx.length)
    part = block(ctx, ctx.t / LAP_MS * ctx.length, width)
    # A crossfade would jump when the block's colour passes the opposite of the background's.
    return mix(ctx.color1, ctx.palette(ctx.t / COLORS_MS, moving=True), part)
