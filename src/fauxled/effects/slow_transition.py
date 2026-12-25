"""Slow Transition: whatever the strip shows turns into the palette, in up to 255 minutes.

"Time" is how many minutes that takes. At 0, which is WLED's default, it is over at once. Another
colour or palette starts a new transition from what the strip shows at that moment. With "Sweep",
the pixels change one after the other instead of all together.

WLED can also call another preset at the end, by a slider that it hides. That is left out here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and what the author of the effect
wrote about it in WLED's pull request 5379
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect

MINUTE_MS = 60_000


@effect("FX_MODE_SLOW_TRANSITION")
def slow_transition(ctx: Context) -> RGB:
    """Fade from what the pixel showed before the last change to its place in the palette."""
    goal = ctx.palette(ctx.along)
    if not ctx.speed:
        return goal
    part = ctx.since / (ctx.speed * MINUTE_MS)
    return crossfade(ctx.before, goal, part * ctx.length - ctx.x if ctx.check2 else part)
