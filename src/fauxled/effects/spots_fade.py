"""Spots Fade: like Spots, but the spots get bigger and smaller all the time.

They are 8 pixels apart. The middle of a spot is always lit. "Width" is how far its light reaches
when it is at its biggest: half of the way to the next spot at 128, and all of it at 255. WLED calls
the other slider "Spread", as in Spots. That label is wrong: it is the speed.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's pull request 5341 about
the label, and the timing of the previews
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.spots import light, zone

APART = 8
ROUND_MS = 1650  # the time in which a spot gets small and big again


@effect("FX_MODE_SPOTS_FADE")
def spots_fade(ctx: Context) -> RGB:
    """Let the reach of the light swing between the middle pixel and its greatest width."""
    length, distance = zone(ctx, APART)
    swing = abs(1 - ctx.t / ROUND_MS % 1 * 2)
    return light(ctx, distance, 1 + length * ctx.intensity / 256 * swing)
