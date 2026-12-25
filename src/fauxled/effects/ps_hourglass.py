"""PS Hourglass: grains of sand fall one by one from the end of the strip and pile up at its start.

When all of them have fallen, they rest for a moment, and then go back to where they were.

- "Interval": the time from one grain to the next, in tenths of a second.
- "Density": how many grains there are. At 0, there is one for each pixel. They fall from beyond the
  end until the strip is full.
- "Color": where the colours come from. From 0, all grains have the one that the slider picks from
  the palette; from 32, one that changes with every turn; from 64, there are two, and from 96 three;
  from 128 they are a part of the palette, and from 160 all of it; from 192 the palette also moves;
  and from 224 the colour depends on the place on the strip.
- "Blur": how long the tail of a falling grain is.
- "Gravity": how fast the grains fall.
- "Colorflip": a grain takes the opposite colour of the palette while it falls.
- "Start": without it, no more grains fall.
- "Fast Reset": all grains go back at once. Otherwise they do so one by one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the look of its preview, and
WLED's pull requests 5188 about the interval and 5890 about a density of 0
"""

from collections.abc import Iterator

from fauxled.color import RGB, added, mix
from fauxled.effect import Context, Step, effect
from fauxled.particles import STEP_MS, Particle, Particles, flare, moved

# What a grain does. Its kind also counts the turns, in steps of four.
WAITS, FALLS, RETURNS = 0, 1, 2
APPEAR_MS = 500
FIRST_MS, REST_MS = 1000, 2300  # the time before the first grain falls, and after the last
RETURN_MS, NEXT_MS = 1200, 400  # the way back, and the time from one grain to the next there
FASTEST = 1.5  # strips per second, for grains that make room for others
PULL = 0.1  # strips per second per second, for every step of "Gravity"
MOVE_MS = 20_000  # in which a moving palette goes round
SECONDS = STEP_MS / 1000


def _many(density: int, length: int) -> int:
    return max(int(density / 255 * length / 1.2), 1) if density else length


def _way(density: int, length: int) -> int:
    """Return how many pixels a grain falls: it is the same for all, so that they keep in order."""
    return max(length - _many(density, length), 1) if density else length


def _eased(part: float) -> float:
    return part * part * (3 - 2 * part)


def step(now: Step, particles: Particles) -> Iterator[Particle]:
    """Let every grain wait, fall or go back, depending on what the one before it does."""
    settings, length = now.settings, now.length
    many, way = _many(settings.intensity, length), _way(settings.intensity, length)
    pull = PULL * (settings.custom3 + 0.5) * length
    fall_ms = 1000 * (2 * way / pull) ** 0.5
    fastest = FASTEST * length

    grains = list(moved(particles, settings.custom2))[:many]
    grains += [
        (float(way + grain), 0.0, float(way + grain), 0.0, 0.0, WAITS)
        for grain in range(len(grains), many)
    ]
    # Here the age of a grain is counted from the moment when it began to do what it does.
    *_, last_age, _, last_kind = grains[-1]
    empty = last_kind % 4 == FALLS and last_age >= fall_ms + REST_MS
    for grain, (x, v, tail, age, _, kind) in enumerate(grains):
        does = kind % 4
        if does == WAITS:
            *_, before_age, _, before = grains[grain - 1]
            free = before == kind + FALLS and before_age >= max(settings.speed, 1) * 100
            if settings.check2 and (free if grain else age >= FIRST_MS):
                kind, age = kind + FALLS, 0.0
        elif does == FALLS:
            *_, after_age, _, after = grains[(grain + 1) % many]
            goes = (after > kind and after_age >= NEXT_MS) or after > kind + 1
            if (empty and (settings.check3 or grain == many - 1)) or (grain < many - 1 and goes):
                kind, age = kind + 1, 0.0
        elif age >= RETURN_MS:
            kind, age = kind + 2, 0.0

        does = kind % 4
        if does == FALLS:
            v = max(v - pull * SECONDS, (grain - x) / SECONDS)  # it stops at its place
        elif does == RETURNS:
            v = (grain + way * _eased(min((age + STEP_MS) / RETURN_MS, 1.0)) - x) / SECONDS
        else:
            v = (way + grain - x) / SECONDS
        v = min(max(v, -fastest), fastest)
        yield x, v, tail, age, grain / many, kind


def _hue(ctx: Context, x: float, grain: float, turn: int) -> float:
    """Return the place in the palette of the colour of a grain, which is 0-1 of all grains."""
    mode, rest = divmod(ctx.custom1, 32)
    first = ctx.random(0, turn)
    return (
        rest / 32,
        first,
        first + int(2 * grain) / 2,
        first + int(3 * grain) / 3,
        rest / 32 + grain / 3,
        grain,
        grain + ctx.t / MOVE_MS,
        x / ctx.length,
    )[mode]


@effect("FX_MODE_PSHOURGLASS", default_palette="Tertiary", step=step)
def ps_hourglass(ctx: Context) -> RGB:
    """Add up the light of the grains."""
    many, way = _many(ctx.intensity, ctx.length), _way(ctx.intensity, ctx.length)
    lights = []
    for (x, _, _, age, grain, kind), part in ctx.near(1.0, ctx.custom2):
        hue = _hue(ctx, x, grain, kind // 4)
        color = ctx.palette(hue, moving=True)
        if ctx.check1:
            fallen = 1 - (x - grain * many) / way
            other = ctx.palette(hue + 0.5, moving=True)
            color = mix(color, other, min(max(fallen, 0.0), 1.0))
        lights.append((color, part * (flare(age + ctx.lag, APPEAR_MS) if kind == WAITS else 1.0)))
    return added(ctx.color2, lights)
