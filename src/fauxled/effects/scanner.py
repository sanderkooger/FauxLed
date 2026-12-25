"""Scanner: a dot moves to the end of the strip and back, and leaves a trail that fades away.

"Trail" is how long a pixel glows after the dot has gone by: 4.7 seconds at 128, as in WLED's
preview, and twice as long for every 64 steps. "Dual" adds a second dot that starts at the other
end. It has the third colour, or looks like the first one while that is black, as it is until
somebody chooses one.

WLED names "Delay" and "Bi-delay", but does not say what they do. Here the dot rests at the start
before it sets out again: as long as it needs for the strip at 128, and twice as long at 255. With
"Bi-delay" it does so at both ends.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB, Blend, cover, crossfade, mix
from fauxled.effect import Context, effect, scale
from fauxled.effects.scan_dual import together

PASS_MS = 1650  # from one end to the other
TRAIL_MS = 4700


def _dot(ctx: Context, x: int, last: int) -> tuple[float, float]:
    """Return which part of the pixel ``x`` the dot covers, and what is left of its trail there."""
    rest = ctx.custom1 / 128
    back = 2 + rest if ctx.check2 else 2.0  # when it is at the start again
    lap = back + rest
    time = ctx.t / PASS_MS % lap
    place = max(min(time, 1, back - time), 0) * last
    # It goes by twice: on its way there and on its way back.
    since = min((time - x / last) % lap, (time - back + x / last) % lap)
    trail = 1 - since * PASS_MS / (TRAIL_MS * scale(ctx.intensity))
    return max(1 - abs(place - x), 0.0), max(trail, 0.0)


def _lit(ctx: Context, color: RGB, part: float, trail: float, fade: Blend) -> RGB:
    """Return a pixel with a trail of this strength, partly covered by the dot that left it."""
    return cover(fade(ctx.color2, color, trail), color, part, fade)


def dots(ctx: Context, *, dual: bool) -> RGB:
    """Return the colour of a pixel under one or two dots and their trails."""
    last = max(ctx.length - 1, 1)
    first = ctx.palette(ctx.along)
    part, trail = _dot(ctx, ctx.x, last)
    if not dual:
        return _lit(ctx, first, part, trail, crossfade)

    second = first if ctx.color3 == BLACK else ctx.color3
    other_part, other_trail = _dot(ctx, last - ctx.x, last)
    one, two = part, (1 - part) * other_part  # the first dot is on top
    part = one + two
    # Only the trail of the dot that went by last is left.
    if other_trail > trail:
        trail = other_trail
        two += (1 - part) * trail
    else:
        one += (1 - part) * trail
    # A crossfade would jump when the colour of both passes the opposite of the background's.
    fade = crossfade if first == second else mix
    return _lit(ctx, together(first, second, one, two), part, trail, fade)


@effect("FX_MODE_LARSON_SCANNER")
def scanner(ctx: Context) -> RGB:
    """Add the second dot if it is wanted."""
    return dots(ctx, dual=ctx.check1)
