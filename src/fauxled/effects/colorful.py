"""Colorful: red, amber, green and blue pixels take turns, and the pattern moves to the start.

"Saturation" makes the colours paler, as in Colorloop. A palette gives the pattern four colours of
its own, from places at equal distances. WLED also offers three colours, but its previews do not
show them, so here they do nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, WHITE, crossfade, mix
from fauxled.effect import Context, effect

PATTERN = RGB(255, 0, 0), RGB(255, 200, 0), RGB(0, 255, 0), RGB(0, 147, 255)
PLACES = 0.3125  # the distance between two of them in a palette
STEP_MS = 1050
FADE = 0.3  # the last part of a step, in which the pixels change; in WLED they do it at once


@effect("FX_MODE_COLORFUL", idle=("color1", "color2", "color3"))
def colorful(ctx: Context) -> RGB:
    """Let each pixel take over the colour of the next one, again and again."""
    step, progress = divmod(ctx.t / STEP_MS, 1)
    number = ctx.x + int(step)
    changed = (progress - (1 - FADE)) / FADE
    return crossfade(_color(ctx, number), _color(ctx, number + 1), changed)


def _color(ctx: Context, number: int) -> RGB:
    place = number % len(PATTERN)
    color = PATTERN[place] if ctx.palette_is_default else ctx.palette(place * PLACES)
    return mix(WHITE, color, ctx.intensity / 128)
