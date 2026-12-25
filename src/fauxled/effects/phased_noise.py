"""Phased Noise: like Phased, but the lights that swell faster and faster form irregular groups.

Each group has one to five lights, by chance. In WLED's preview there are up to eleven, and the
fastest of them would flash too often here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.phased import swelling

PART = 3  # in every so many pixels, a group begins at a random one


@effect("FX_MODE_PHASEDNOISE")
def phased_noise(ctx: Context) -> RGB:
    """Count the pixel from the last one at which a group began."""
    part = ctx.x // PART
    start = _start(ctx, part)
    if start > ctx.x:
        start = _start(ctx, part - 1)
    return swelling(ctx, 1 + ctx.x - start)


def _start(ctx: Context, part: int) -> int:
    return part * PART + int(PART * ctx.random(part)) if part >= 0 else 0
