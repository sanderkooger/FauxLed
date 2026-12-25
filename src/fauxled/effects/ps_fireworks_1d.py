"""PS Fireworks 1D: a rocket climbs along the strip, bursts into sparks, and they fade as they fall.

- "Gravity": how soon the rocket has lost its speed, and how strongly the sparks are pulled back.
- "Explosion": how many sparks there are, and how far they fly.
- "Firing side": how likely the rocket is to come from the end of the strip. At 0 it always comes
  from the start.
- "Blur": how long the tails are.
- "Color": up to 15, how much colour the sparks have, from none to almost all; from 16, all of it;
  from 24, the colour depends on their speed; and at 31 on their age, or with "Colorful" on their
  place on the strip.
- "Colorful": every spark has a colour of its own. Otherwise all those of a rocket have the same.
- "Trail": the rocket leaves glowing dust behind.
- "Smooth": everything is two pixels wide instead of one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from collections.abc import Iterator

from fauxled.color import RGB, WHITE, added, mix
from fauxled.effect import Context, Step, effect
from fauxled.particles import STEP_MS, Particle, Particles, flare, lost, moved

# Kinds of particles. They are negative if the rocket has come from the end of the strip.
ROCKET, FLASH, SPARK, DUST = 1, 2, 3, 4
LIFE_MS = {FLASH: 300, SPARK: 1900, DUST: 600}
LOWEST, HIGHEST = 0.4, 0.9  # where a rocket bursts, as a part of the strip
BRAKE_MS = 600  # of the sparks
APPEAR_MS = 100
AT_ONCE = 0.05  # how likely the next rocket is in each step once the sky is dark
EMBER = RGB(255, 100, 10)
SECONDS = STEP_MS / 1000


def _blast(explosion: int) -> float:
    """Return how fast the fastest spark is, in strips per second."""
    return 0.25 + 0.75 * explosion / 255


def _burst(now: Step, x: float, tail: float, side: int) -> Iterator[Particle]:
    settings, length = now.settings, now.length
    yield x, 0.0, tail, 0.0, 0.0, side * FLASH  # The tail of the rocket has yet to catch up.
    many = 4 + round(settings.intensity / 255 * min(length / 3, 20))
    for number in range(many):
        way = 2 * (number + now.random(0, now.number, number)) / many - 1
        hue = now.random(1, now.number, number if settings.check1 else 0)
        yield x, way * _blast(settings.intensity) * length, x, 0.0, hue, side * SPARK


def step(now: Step, particles: Particles) -> Iterator[Particle]:
    """Let the rocket climb or burst, and the sparks fall."""
    settings, length = now.settings, now.length
    climb_ms = 1200 - 500 * settings.speed / 255
    keeps, pull = 1 - STEP_MS / BRAKE_MS, 0.7 * settings.speed / 255 * length * SECONDS
    dark = True
    for x, v, tail, age, hue, kind in moved(particles, settings.custom2):
        side = 1 if kind > 0 else -1
        if kind == side * ROCKET:
            dark = False
            if age >= climb_ms:
                yield from _burst(now, x, tail, side)
                continue
            if settings.check2 and now.random(2, now.number) < 0.6:
                yield x, -v * 0.3 * now.random(3, now.number), x, 0.0, 0.0, side * DUST
            # It slows down evenly, and stops where it bursts. Its hue is this place on the strip.
            passes = min(STEP_MS / (climb_ms - age), 1.0)  # of the time that is left
            v = (hue * (length - 1) - x) * (1 - (1 - passes) ** 2) / SECONDS
            yield x, v, tail, age, hue, kind
            continue
        if kind == side * SPARK:
            v = v * keeps - side * pull
        if age < LIFE_MS[abs(kind)] and not lost((x, v, tail, age, hue, kind), length, 2.0):
            dark = False
            yield x, v, tail, age, hue, kind

    if dark and (now.number == 1 or now.random(4, now.number) < AT_ONCE):
        high = LOWEST + (HIGHEST - LOWEST) * now.random(5, now.number)
        if now.random(6, now.number) < settings.custom1 / 255:
            yield length + 0.5, 0.0, length + 0.5, 0.0, 1 - high, -ROCKET
        else:
            yield -1.5, 0.0, -1.5, 0.0, high, ROCKET


def _color(ctx: Context, spark: Particle) -> RGB:
    x, v, _, age, hue, _ = spark
    if ctx.custom3 == 31:
        return ctx.palette(x / ctx.length if ctx.check1 else age / LIFE_MS[SPARK])
    if ctx.custom3 >= 24:
        return ctx.palette(abs(v) / _blast(ctx.intensity) / ctx.length)
    color = ctx.palette(hue, moving=True)
    return color if ctx.custom3 >= 16 else mix(WHITE, color, ctx.custom3 / 16)


@effect("FX_MODE_PSFIREWORKS1D", default_palette="Party", step=step)
def ps_fireworks_1d(ctx: Context) -> RGB:
    """Add up the light of the rocket and of what it has become."""
    lights = []
    for particle, part in ctx.near(2.0 if ctx.check3 else 1.0, ctx.custom2):
        kind, age = abs(particle[5]), particle[3] + ctx.lag
        if kind == FLASH:
            part *= flare(age + 1, 1, LIFE_MS[FLASH])  # as light as the rocket was
        elif kind != ROCKET:
            part *= flare(age, APPEAR_MS, LIFE_MS[kind])
        color = _color(ctx, particle) if kind == SPARK else EMBER if kind == DUST else WHITE
        lights.append((color, part))
    return added(ctx.color2, lights)
