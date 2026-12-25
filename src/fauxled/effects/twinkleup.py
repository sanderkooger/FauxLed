"""Twinkleup: lights swell up here and there and sink again, all at one pace but not in step.

The intensity is how many of them do: none at 0, half at 128 and all at 255. In WLED's preview it is
always the same pixels, and the others stay dark. Here it changes from one turn to the next, so that
none of a few bulbs is left out. The colour of each light slowly wanders through the palette.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the preview
"""

from math import pi, sin

from fauxled.color import RGB, mix
from fauxled.effect import Context, effect

TURN_MS = 2030
WANDER_MS = 23_000  # the time in which a light goes through the whole palette


@effect("FX_MODE_TWINKLEUP")
def twinkleup(ctx: Context) -> RGB:
    """Decide for each turn of the pixel whether it lights up."""
    turn, phase = divmod(ctx.t / TURN_MS + ctx.random(0, ctx.x), 1)
    if ctx.random(1, ctx.x, int(turn)) >= ctx.intensity / 255:
        return ctx.color2
    color = ctx.palette(ctx.random(2, ctx.x) + ctx.t / WANDER_MS, moving=True)
    return mix(ctx.color2, color, sin(pi * phase))
