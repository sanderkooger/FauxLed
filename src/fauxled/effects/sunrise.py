"""Sunrise: the sun slowly rises or sets in the middle of the strip.

The palette is the sky, from the night at its start to full daylight at its end. "Time" is not a
speed, but says what the sun does:

- 0: it stands still, in full daylight.
- 1 to 60: it rises in so many minutes, and stays.
- 61 to 120: it sets, in 1 to 60 minutes, and stays away.
- 121 to 255: it goes up and down all the time, every 26 seconds at 121 and every 6 at 255.

"Width" is how far full daylight reaches: only the middle at 0, half of the strip at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect, scale

MINUTE_MS = 60_000
DAY_MS = 24_000  # the time in which it goes up and down at a value of 128


def height(ctx: Context) -> float:
    """Return how high the sun stands, from 0 at night to 1 by day."""
    if ctx.speed > 120:
        return 1 - abs(ctx.t * scale(ctx.speed) / DAY_MS * 2 % 2 - 1)
    if ctx.speed > 60:
        return max(1 - ctx.t / ((ctx.speed - 60) * MINUTE_MS), 0.0)
    return min(ctx.t / (ctx.speed * MINUTE_MS), 1.0) if ctx.speed else 1.0


@effect("FX_MODE_SUNRISE", default_palette="Fire")
def sunrise(ctx: Context) -> RGB:
    """Take a colour nearer to the night the further the pixel is from the middle."""
    steps = abs(2 * ctx.x - ctx.length + 1) // 2  # the middle is two pixels if the length is even
    nearness = 1 - steps / (ctx.length / 2)
    return ctx.palette(height(ctx) * nearness * (1 + ctx.intensity / 255))
