"""Fireworks 1D: a white rocket climbs along the strip and bursts into sparks in many colours.

It gets slower on its way and bursts at 40 to 90 % of the strip. The sparks fly both ways and are
white at first. The second colour lies behind everything.

- "Gravity": how far the sparks fall back to the end from which the rocket came: not at all at 0.
- "Firing side": this end. It is always the start of the strip at 0, always the end at 255, and one
  of the two by chance in between.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its previews
"""

from fauxled.color import RGB, WHITE, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan import between

SHELL_MS = 3500  # from one rocket to the next
CLIMB_MS, BURST_MS = 1100, 1900
WHITE_MS = 500  # the time in which a spark takes on its colour
REACH = 0.5  # how far the fastest sparks fly, as a part of the strip
FALL = 0.4  # how far all of them fall at a gravity of 128


@effect("FX_MODE_EXPLODING_FIREWORKS", default_palette="Rainbow", idle=("color1",))
def fireworks_1d(ctx: Context) -> RGB:
    """Show the rocket on its way up, or else the sparks that are near the pixel."""
    turn, into = divmod(ctx.t, SHELL_MS)
    shell = int(turn)
    last = ctx.length - 1
    x = last - ctx.x if ctx.random(shell, 0) < ctx.intensity / 255 else ctx.x
    top = round((0.4 + 0.5 * ctx.random(shell, 1)) * last)  # a whole pixel, so that nothing jumps
    if into < CLIMB_MS:
        place = top * (1 - (1 - into / CLIMB_MS) ** 2)
        return cover(ctx.color2, WHITE, between(x, place, place + 1))

    age = (into - CLIMB_MS) / BURST_MS
    if age >= 1:
        return ctx.color2
    middle = top - FALL * ctx.speed / 128 * age**2 * ctx.length  # of the sparks; all of them fall
    reach = REACH * (1 - (1 - age) ** 2) * ctx.length  # how far the fastest one is from there
    many = min(max(3 * ctx.length // 4, 3), 24)
    color = ctx.color2
    for spark in range(many):
        speed = 2 * (spark + ctx.random(shell, 2, spark)) / many - 1
        near = 1 - abs(middle + speed * reach - x)
        if near > 0:
            own = mix(WHITE, ctx.palette(ctx.random(shell, 3, spark)), age * BURST_MS / WHITE_MS)
            color = mix(color, mix(ctx.color2, own, 1 - age**2), near)
    return color
