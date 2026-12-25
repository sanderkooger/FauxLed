"""Tetrix: bricks of light fall to the start of the strip and pile up, until it is full.

Then all of them fade out, and it starts over. Each brick has another colour of the palette; with
"One color", all bricks of a pile have the same. "Width" is that of a brick: 1 pixel at 0, 4 at 128
and 16 at 255. WLED presets a speed and a width of 0; its preview has other values, and nothing says
whether 0 has a special meaning. In WLED they fall more than twice as fast, which a few bulbs could
not show.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, cover, crossfade
from fauxled.effect import Context, effect, scale
from fauxled.effects.scan import between
from fauxled.effects.wipe_random import random_color

STEP_MS = 75  # the time in which a brick falls by a pixel
FADE_MS, PAUSE_MS = 1000, 500


@effect("FX_MODE_TETRIX", default_palette="Rainbow", idle=("color1",))
def tetrix(ctx: Context) -> RGB:
    """Find out which brick is falling and how far it is, and look whether it covers the pixel."""
    width = min(round(4 * scale(ctx.intensity)), ctx.length)
    ways = range(ctx.length, 0, -width)  # how far each brick falls, in pixels
    pile, into = divmod(ctx.t, sum(ways) * STEP_MS + FADE_MS + PAUSE_MS)
    fallen, brick = into / STEP_MS, 0
    for way in ways:
        if fallen < way:
            break
        fallen -= way
        brick += 1

    def color(number: int) -> RGB:
        return random_color(ctx, int(pile) if ctx.check1 else int(pile) * len(ways) + number)

    if ctx.x < brick * width:
        faded = fallen * STEP_MS / FADE_MS if brick == len(ways) else 0.0
        return crossfade(color(ctx.x // width), ctx.color2, faded)
    bottom = ctx.length - fallen
    return cover(ctx.color2, color(brick), between(ctx.x, bottom, bottom + width))
