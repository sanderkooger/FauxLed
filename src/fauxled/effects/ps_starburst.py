"""PS Starburst: stars burst anywhere on the strip and send out glowing fragments.

These are white at first, soon take on a colour, stop after a moment and fade.

- "Chance": how often a star bursts, from every six seconds to more than twice a second.
- "Fragments": how many there are, from two to five on a short strip, or fourteen on a long one.
- "Size": how many pixels a fragment covers.
- "Blur": how long its tail is.
- "Cooling": how long the fragments glow, from half a second to three seconds.
- "Gravity": they fall towards the start of the strip.
- "Colorful": every fragment has a colour of its own. Otherwise all those of a star have the same.
- "Push": the fragments bounce off each other.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from collections.abc import Iterable

from fauxled.color import RGB, WHITE, added, mix
from fauxled.effect import Context, Step, effect, scale
from fauxled.particles import STEP_MS, Particle, Particles, flare, moved, pushed, size

STAR_MS = 1600  # from one star to the next, with the slider in the middle
NEAREST, FARTHEST = 0.15, 0.45  # how far the fragments fly at most, as a part of the strip
BRAKE_MS = 300
APPEAR_MS, WHITE_MS = 100, 500
PULL = 0.3  # strips per second per second
SECONDS = STEP_MS / 1000


def _life_ms(cooling: int) -> float:
    return 500 + 2500 * cooling / 31


def step(now: Step, particles: Particles) -> Iterable[Particle]:
    """Let the fragments slow down and fade, and let a new star burst now and then."""
    settings, length = now.settings, now.length
    life_ms, keeps = _life_ms(settings.custom3), 1 - STEP_MS / BRAKE_MS
    pull = PULL * length * SECONDS if settings.check1 else 0.0
    fragments = [
        (x, v * keeps - pull, tail, age, hue, kind)
        for x, v, tail, age, hue, kind in moved(particles, settings.custom2)
        if age < life_ms
    ]
    if now.due(STAR_MS / scale(settings.speed)):
        x = now.random(0, now.number) * (length - 1)
        far = (NEAREST + (FARTHEST - NEAREST) * now.random(1, now.number)) * length
        many = 2 + round(settings.intensity / 255 * min(max(length / 6, 3), 12))
        for number in range(many):
            way = 2 * now.random(2, now.number, number) - 1
            hue = now.random(3, now.number, number if settings.check2 else 0)
            fragments.append((x, way * far * 1000 / BRAKE_MS, x, 0.0, hue, 0))
    return pushed(fragments, size(settings.custom1, length)) if settings.check3 else fragments


@effect("FX_MODE_PSSTARBURST", default_palette="Party", step=step)
def ps_starburst(ctx: Context) -> RGB:
    """Add up the light of the fragments."""
    life_ms = _life_ms(ctx.custom3)
    lights = []
    for (_, _, _, age, hue, _), part in ctx.near(size(ctx.custom1, ctx.length), ctx.custom2):
        age += ctx.lag
        color = mix(WHITE, ctx.palette(hue, moving=True), min(age / WHITE_MS, 1.0))
        lights.append((color, part * flare(age, APPEAR_MS, life_ms)))
    return added(ctx.color2, lights)
