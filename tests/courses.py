"""Native effects on a strip of a given length, and what they want its lamps to show."""

from fauxled.color import RGB, ColorTemperature
from fauxled.effect import Settings
from fauxled.manifest import load_palettes
from fauxled.native import LIMITS, Course, Look, Motion, NativeSpec
from fauxled.natives import NATIVES

PALETTES = {palette.name: palette.index for palette in load_palettes()}


def named(name: str) -> NativeSpec:
    """Return a native effect by its code, without what they all begin with."""
    return NATIVES[f"FAUXLED_{name}"]


def course(
    spec: NativeSpec,
    length: int = 5,
    seconds: float = 1.0,
    direction: str = "forward",
    **others: float | RGB | ColorTemperature,
) -> Course:
    """Return a native effect on a strip, with any control and any other field of a course."""
    look = {name: others[name] for name in others.keys() & {"speed", "seed"}}
    moves = {name: others[name] for name in others.keys() & LIMITS.keys()}
    settings = {name: others[name] for name in others.keys() - look.keys() - moves.keys()}
    motion = Motion(seconds, direction, **moves)  # type: ignore[arg-type]
    return Course(spec, Settings(**settings), motion, length=length, **look)  # type: ignore[arg-type]


def looks(on: Course, lamp: int, ticks: int) -> list[Look]:
    """Return what a lamp shows at the end of so many ticks, from the first one that has it."""
    first = on.place(lamp)
    found = [on.look(lamp, tick) for tick in range(first, first + ticks)]
    return [look for look in found if look is not None]
