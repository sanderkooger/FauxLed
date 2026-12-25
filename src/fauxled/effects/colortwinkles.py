"""Colortwinkles: pixels light up here and there in random colours of the palette and fade away.

- "Fade speed": how fast. At 128, a twinkle swells for 0.3 seconds and fades for two more.
- "Spawn speed": how often a pixel lights up: every 24 seconds at 0, every three seconds at 128 and
  every 2.4 seconds at 255.

In WLED, both take about half the time. That could flash too often here. On a strip of six to nine
pixels, each of them waits a little longer, because only one lights up at a time.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its previews
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale

TURN_MS, LATEST_MS = 480, 100  # one pixel of a group lights up early in each turn, or none
GROUP = 5  # pixels
MANY = 10  # pixels: on so many, one alone does not make the whole strip flash
LIFE_MS = 2200
RISE = 1 / 7  # the part of its life in which a twinkle swells


def lit(ctx: Context, chance: float, first: float, last: float) -> list[tuple[float, float]]:
    """Return when the pixel lights up between two moments, in ms, with a random number for each.

    ``chance`` is how likely it is that a pixel of its group does so in a turn. A short strip is one
    group, so that there are never four in a second.
    """
    size = GROUP if ctx.length >= MANY else max(ctx.length, GROUP)
    group, place = divmod(ctx.x, size)
    shift = TURN_MS * ctx.random(group)  # or else all groups would do so at the same time
    found = []
    for turn in range(int((first - shift) // TURN_MS), int((last - shift) // TURN_MS) + 1):
        if 0 <= ctx.random(group, turn, 0) * size - place < chance:
            moment = shift + turn * TURN_MS + LATEST_MS * ctx.random(group, turn, 1)
            if first < moment <= last:
                found.append((moment, ctx.random(group, turn, 2)))
    return found


@effect("FX_MODE_COLORTWINKLE", default_palette="Party")
def colortwinkles(ctx: Context) -> RGB:
    """Lay the twinkles of the pixel over each other, the newest on top."""
    life = LIFE_MS / scale(ctx.speed)
    chance = 1 - 0.9 * (1 - ctx.intensity / 255) ** 2
    color = BLACK
    for moment, own in lit(ctx, chance, ctx.strip_t - life, ctx.strip_t):
        age = (ctx.strip_t - moment) / life
        color = mix(color, ctx.palette(own), min(age / RISE, (1 - age) / (1 - RISE)))
    return color
