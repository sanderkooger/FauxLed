"""Dissolve: pixel after pixel in random order takes on the first colour, then the second one again.

"Repeat speed" is how often such a pass begins, and "Dissolve speed" how fast the pixels follow each
other in it. If a pass takes longer than the time until the next one, some pixels are left out. With
"Complete" the next pass waits for them. "Random" gives every pixel a random colour each time: of
the palette, or any hue while that is "Default". WLED names both checkboxes, but does not say what
they do.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import HS, RGB, hs_to_rgb
from fauxled.effect import Context, effect, scale

REPEAT_MS = 3700  # from the start of a pass to that of the next one
PASS_MS = 800  # of strip time, because the repeat speed does not count here
MEMORY = 16  # how many passes to look back; with the slowest ones 1 pixel in 250 needs more


def last_pass(ctx: Context, *, complete: bool) -> int:
    """Return the number of the last pass that changed this pixel; even ones light it up."""
    time = ctx.t / REPEAT_MS
    duration = PASS_MS / scale(ctx.intensity) * scale(ctx.speed) / REPEAT_MS
    if complete and duration > 1:
        time, duration = time / duration, 1.0
    now = int(time)
    for number in range(now, max(now - MEMORY, -1), -1):
        if number + duration * ctx.random(number, ctx.x, 0) <= min(time, number + 1):
            return number
    return -1  # as if none had come yet


@effect("FX_MODE_DISSOLVE")
def dissolve(ctx: Context) -> RGB:
    """Show the palette if the last pass was one that lights up the pixels."""
    number = last_pass(ctx, complete=ctx.check2)
    if number % 2:
        return ctx.color2
    if not ctx.check1:
        return ctx.palette(ctx.along)
    place = ctx.random(number, ctx.x, 1)
    return hs_to_rgb(HS(360 * place, 100)) if ctx.palette_is_default else ctx.palette(place)
