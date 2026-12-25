"""PacMan: he runs to a power dot with ghosts behind him, turns round and chases them away.

While he does, the ghosts are blue, and blink when they get near the start of the strip. From there
he sets out for the next power dot. After the last one, at the end of the strip, it starts over.

- "# of PowerDots": from one to one for every four pixels, evenly spread. They blink.
- "Blink distance": how near to the start the ghosts blink, from nowhere to everywhere.
- "# of Ghosts": from one to eight.
- "Dots": white dots lie on every second pixel until he eats them. With "Compact", they lie on each.
- "Smear": all of them leave their colours behind.
- "Blur": how much of its light a pixel shares with its neighbours.

A palette gives the ghosts its colours; WLED does not say what one is for. In WLED's preview he runs
five times as fast, and what blinks does so three times a second, which would flash too often here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the timing of its preview, and
what the author of the effect wrote about it in WLED's pull requests 4536 and 4891
"""

from fauxled.color import BLACK, RGB, linear_to_rgb, rgb_to_linear
from fauxled.effect import Context, effect

STEP_MS = 500  # the time that he needs for a pixel
BLINK_MS = 1000
YELLOW, BLUE, WHITE = RGB(255, 255, 0), RGB(0, 0, 255), RGB(255, 255, 255)
POWER, DOT = RGB(255, 110, 0), RGB(110, 110, 110)
GHOSTS = RGB(255, 0, 0), RGB(255, 60, 200), RGB(0, 255, 255), RGB(255, 130, 0)

type Chase = tuple[float, float, bool]


def _power_dots(ctx: Context) -> list[int]:
    count = 1 + (max(ctx.length // 4, 1) - 1) * ctx.intensity // 255
    return [round(ctx.length * (number + 1) / count) - 1 for number in range(count)]


def _chase(ctx: Context, power_dots: list[int]) -> Chase:
    """Return where he is, how far everything is eaten, and whether he is chasing the ghosts."""
    steps = ctx.t / STEP_MS % max(2 * sum(power_dots), 1)
    eaten = 0.0
    for dot in power_dots:
        if steps < dot:
            return steps, max(steps, eaten), False
        eaten = dot
        if steps < 2 * dot:
            return 2 * dot - steps, eaten, True
        steps -= 2 * dot
    return 0.0, eaten, False


def _ghosts(ctx: Context, place: float) -> list[float]:
    """Return where the ghosts are: behind him, and so ahead of him when he runs back."""
    gap = 2 if ctx.length >= 16 else 1
    return [place - gap * (2 + ghost) for ghost in range(1 + ctx.custom3 // 4)]


def _ghost(ctx: Context, ghost: int) -> RGB:
    if ctx.palette_is_default:
        return GHOSTS[ghost % len(GHOSTS)]
    return ctx.palette(ghost / (1 + ctx.custom3 // 4), moving=True)


def _left_behind(ctx: Context, x: int, chase: Chase) -> RGB | None:
    """Return the colour of the last one who went by, if anybody has in this game."""
    place, eaten, chasing = chase
    if x > eaten:
        return None
    ghosts = _ghosts(ctx, place)
    if chasing and x >= min(ghosts):
        return YELLOW if x >= place else BLUE
    passed = sum(ghost >= x for ghost in ghosts)
    return _ghost(ctx, passed - 1) if passed else YELLOW


def _lane(ctx: Context, x: int, chase: Chase, power_dots: list[int]) -> RGB:
    """Return what lies on a pixel."""
    if ctx.check2 and (left := _left_behind(ctx, x, chase)):
        return left
    if x <= chase[1]:
        return BLACK
    if x in power_dots:
        return POWER if ctx.strip_t / BLINK_MS % 1 < 0.5 else BLACK
    return DOT if ctx.check1 and (ctx.check3 or x % 2 == 0) else BLACK


def _together(shares: list[tuple[float, RGB]]) -> RGB:
    """Add up light: this share of each colour."""
    lights = [[share * light for light in rgb_to_linear(color)] for share, color in shares]
    red, green, blue = map(sum, zip(*lights, strict=True))
    return linear_to_rgb(red, green, blue).color


def _pixel(ctx: Context, x: int, chase: Chase, power_dots: list[int]) -> RGB:
    """Let him and the ghosts cover what lies on a pixel, each as much of it as they stand on."""
    place, _, chasing = chase
    shares = [(max(1 - abs(place - x), 0.0), YELLOW)]
    for ghost, where in enumerate(_ghosts(ctx, place)):
        near = where < ctx.length * ctx.custom1 / 256
        chased = WHITE if near and ctx.strip_t / BLINK_MS % 1 >= 0.5 else BLUE
        shares.append((max(1 - abs(where - x), 0.0), chased if chasing else _ghost(ctx, ghost)))
    free = 1 - sum(share for share, _ in shares)
    return _together([*shares, (free, _lane(ctx, x, chase, power_dots))])


@effect("FX_MODE_PACMAN")
def pacman(ctx: Context) -> RGB:
    """Draw the pixel, and for the blur its neighbours too."""
    power_dots = _power_dots(ctx)
    chase = _chase(ctx, power_dots)
    color = _pixel(ctx, ctx.x, chase, power_dots)
    if not ctx.custom2:
        return color
    share = ctx.custom2 / 255 / 3
    before, after = (
        _pixel(ctx, x, chase, power_dots) if 0 <= x < ctx.length else color
        for x in (ctx.x - 1, ctx.x + 1)
    )
    return _together([(share, before), (1 - 2 * share, color), (share, after)])
