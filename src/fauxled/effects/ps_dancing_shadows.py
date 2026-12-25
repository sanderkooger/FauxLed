"""PS Dancing Shadows: spotlights rush across the strip, both ways, each at a speed of its own.

Some of them are bands of up to seven pixels, others a few lines with a dark pixel between them. On
a short strip they are narrower.

- "# of shadows": how many of them there are at the same time.
- "Blur": how long the tail is that they leave behind.
- "Color Cycle": how fast their colours change.
- "Smear": the longest tail there is, whatever "Blur" says.
- "Position Color": the colour depends on the place on the strip. Otherwise each has its own.
- "Smooth": every line is two pixels wide instead of one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from collections.abc import Iterator

from fauxled.color import RGB, added
from fauxled.effect import Context, Step, effect
from fauxled.particles import STEP_MS, Particle, Particles, lost, moved

FASTEST_MS, SLOWEST_MS = 2000, 5000  # from one end of the strip to the other
SHORTEST_MS = 300  # from one to the next
WIDEST, MOST_LINES = 7, 4
DOTTED = 0.4  # how many of them have dark pixels, as a part of all
CYCLE_MS = 2500  # how fast the colours change at most


def step(now: Step, particles: Particles) -> Iterator[Particle]:
    """Let them all go on, and send in another one if some are missing."""
    settings, length = now.settings, now.length
    width = 2.0 if settings.check3 else 1.0
    turn = settings.custom2 / 255 * STEP_MS / CYCLE_MS
    blur = 255 if settings.check1 else settings.custom1
    there = set()
    for x, v, tail, age, hue, kind in moved(particles, blur):
        if not lost((x, v, tail, age, hue, kind), length, width):
            there.add(kind)
            yield x, v, tail, age, (hue + turn) % 1, kind

    wanted = 1 + round(settings.intensity / 255 * max(3, min(length / 8, 10)))
    usual_ms = (FASTEST_MS + SLOWEST_MS) / 2
    if len(there) < wanted and now.due(max(usual_ms / wanted / 1.5, SHORTEST_MS)):
        chance = [now.random(number, now.number) for number in range(5)]
        pass_ms = FASTEST_MS + (SLOWEST_MS - FASTEST_MS) * chance[0]
        lines = 1 + int(chance[1] * min(length / 6, WIDEST))
        apart = 1 if chance[2] >= DOTTED else 2
        for line in range(min(lines, MOST_LINES) if apart == 2 else lines):
            x, v = -(width + 1) / 2 - line * apart, length / pass_ms * 1000
            if chance[3] < 0.5:
                x, v = length - 1 - x, -v
            yield x, v, x, 0.0, chance[4], now.number


@effect("FX_MODE_PSDANCINGSHADOWS", default_palette="Party", step=step)
def ps_dancing_shadows(ctx: Context) -> RGB:
    """Add up the light of the lines."""
    blur = 255 if ctx.check1 else ctx.custom1
    lights = []
    for (x, _, _, _, hue, _), part in ctx.near(2.0 if ctx.check3 else 1.0, blur):
        color = ctx.palette(x / ctx.length) if ctx.check2 else ctx.palette(hue, moving=True)
        lights.append((color, part))
    return added(ctx.color2, lights)
