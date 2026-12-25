"""Fireworks Starburst: stars burst at random places and break into fragments that fade away.

A star is white at first. It grows for half a second and takes on a random colour of the palette.
Then it gets gaps, until only its fragments are left.

- "Chance": how often a star bursts: on every 16 pixels, once in seven seconds at 0, and once in two
  seconds at 255.
- "Fragments": into how many pieces it breaks: from two at 0 up to ten at 255.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a
strip here has none, it stays dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the previews
"""

from fauxled.color import BLACK, RGB, WHITE, mix
from fauxled.effect import Context, effect

APART = 16  # the pixels of a zone, about; each has stars of its own
TURN_MS = 1800  # one star can burst in a zone in each
LATEST = 0.4  # in a turn, as a part of it
GROW_MS, SPLIT_MS, LIFE_MS = 600, 1000, 1800  # when it stops growing, is split, and is gone
RISE_MS = 100
WHITE_MS = 300  # the time in which it takes on its colour
FEWEST, MOST = 2, 10


@effect("FX_MODE_STARBURST", default_palette="Rainbow")
def fireworks_starburst(ctx: Context) -> RGB:
    """Lay the stars that reach the pixel over the second colour."""
    color = BLACK if ctx.check2 else ctx.color2
    zones = max(round(ctx.length / APART), 1)
    size = ctx.length / zones
    chance = 1 - 0.75 * (1 - ctx.speed / 255) ** 2
    pieces = FEWEST + round((MOST - FEWEST) * ctx.intensity / 255)
    own = int((ctx.x + 0.5) / size)  # a star does not reach further than into the next zone
    for zone in range(max(own - 1, 0), min(own + 2, zones)):
        now = ctx.t / TURN_MS + ctx.random(zone, 0)
        for turn in (int(now) - 1, int(now)):
            age = (now - turn - LATEST * ctx.random(zone, 1, turn)) * TURN_MS
            if not 0 <= age < LIFE_MS or ctx.random(zone, 2, turn) >= chance:
                continue
            way = ctx.x - int((zone + ctx.random(zone, 3, turn)) * size)  # from its middle
            reach = (0.4 + 0.6 * ctx.random(zone, 4, turn)) * size
            grown = reach * (1 - max(1 - age / GROW_MS, 0) ** 2)
            if abs(way) > grown + 1:
                continue
            step = 2 * reach / pieces  # from one fragment to the next
            places = (int((n + ctx.random(zone, 5, turn, n)) * step - reach) for n in range(pieces))
            gap = min(abs(way - place) for place in places)  # from the nearest fragment
            left = step * min(max((SPLIT_MS - age) / (SPLIT_MS - GROW_MS), 0), 1)
            level = min(1 + grown - abs(way), 1 + left - gap, 1)
            level *= min(age / RISE_MS, 1 - (age / LIFE_MS) ** 3)
            tone = mix(WHITE, ctx.palette(ctx.random(zone, 6, turn)), age / WHITE_MS)
            color = mix(color, tone, level)
    return color
