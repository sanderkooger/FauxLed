"""Stream 2: random colours of every kind, also pale and dark ones, flow to the end of the strip.

From one band of colour to the next, usually only one of red, green and blue changes.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, cover
from fauxled.effect import Context, effect
from fauxled.effects.stream import STEP_MS

WIDTH = 13  # each of red, green and blue changes once in so many pixels, at a random place


@effect("FX_MODE_RANDOM_CHASE")
def stream_2(ctx: Context) -> RGB:
    """Let the colours flow on by a pixel in each step."""
    step, progress = divmod(ctx.t / STEP_MS, 1)
    place = ctx.x - int(step)
    return cover(_color(ctx, place), _color(ctx, place - 1), progress)


def _color(ctx: Context, place: int) -> RGB:
    return RGB(*(_channel(ctx, place, channel) for channel in range(3)))


def _channel(ctx: Context, place: int, channel: int) -> int:
    part, into = divmod(place, WIDTH)
    if into < ctx.random(channel, part, 0) * WIDTH:
        part -= 1  # the change of this part is still to come
    return int(ctx.random(channel, part, 1) * 256)
