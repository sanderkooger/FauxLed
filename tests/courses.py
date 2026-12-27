"""Native effects on a strip of a given length, and the edges that its lamps are on."""

from fauxled.effect import Settings
from fauxled.manifest import load_palettes
from fauxled.native import LIMITS, Course, Edge, Motion, NativeSpec
from fauxled.natives import NATIVES

PALETTES = {palette.name: palette.index for palette in load_palettes()}


def named(name: str) -> NativeSpec:
    """Return a native effect by its code, without what they all begin with."""
    return NATIVES[f"FAUXLED_{name}"]


def course(
    spec: NativeSpec,
    length: int = 5,
    seconds: float = 4.0,
    direction: str = "forward",
    **others: float,
) -> Course:
    """Return a native effect on a strip, with any control and any other field of a course."""
    look = {name: others[name] for name in others.keys() & {"shortest", "speed", "seed", "whites"}}
    moves = {name: others[name] for name in others.keys() & LIMITS.keys()}
    settings = {name: others[name] for name in others.keys() - look.keys() - moves.keys()}
    motion = Motion(seconds, direction, **moves)
    return Course(spec, Settings(**settings), motion, length=length, **look)


def edges(on: Course, lamp: int, until: float, begin: float = 0.0) -> list[Edge]:
    """Return the edges that a lamp is on, one after another."""
    found = [on.edge(lamp, begin)]
    while found[-1].end < until:
        found.append(on.edge(lamp, found[-1].end))
    return found


def changing(path: list[Edge]) -> list[Edge]:
    """Return the edges for which a lamp needs a command."""
    return [edge for edge in path if edge.origin != edge.target]
