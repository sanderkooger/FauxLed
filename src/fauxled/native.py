"""The API of native effects, which are made of ticks.

A tick is a time in seconds, such as 1 or 0.5. In every tick, each lamp gets one command: a colour,
a brightness or both, and how long to take for the way there. A lamp fades by itself, so a command
that lasts for the whole tick and is followed by the next one is a light that never stands still.
The first colours come in one by one: in the first tick there is only one lamp that takes part, in
the second one there are two, and so on. Whoever sets the pace says how long a tick is, and nothing
else does: no lamp makes it longer (docs/adr/0027).

An effect is a pure function. It is given what was chosen, the number of a lamp and that of a tick,
and returns what the lamp shows at the end of that tick. It neither knows the lamps nor sends them
anything: ``fauxled.planner`` makes commands of it, and ``fauxled.driver`` is the way to the lamps.
docs/adr/0025 has the reasons, and docs/adr/0018 what the effects have in common.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from typing import NamedTuple

from fauxled.color import BLACK, RGB, dimmed
from fauxled.effect import Settings
from fauxled.manifest import load_palettes
from fauxled.palette import Colors, Meta, stops_of
from fauxled.ring import Stop, Stops, along, different, lighted, ring
from fauxled.rng import Random

# --- what a user can set besides the palette and the colours --------------------------------------

FORWARD, BACKWARD, CENTER_OUT, EDGES_IN, BACK_AND_FORTH = DIRECTIONS = (
    "forward",
    "backward",
    "center_out",
    "edges_in",
    "back_and_forth",
)
ONE_WAY = DIRECTIONS[:4]  # for an effect that cannot run back
MIN_SECONDS, MAX_SECONDS = 0.1, 60.0  # that a tick may be asked to last
MAX_INTENSITY = 255  # as in WLED
MAX_WIDTH = 100  # spots

# The numbers among these controls, and from where to where each of them goes.
LIMITS: Mapping[str, tuple[float, float]] = {
    "seconds_per_spot": (MIN_SECONDS, MAX_SECONDS),
    "intensity": (0, MAX_INTENSITY),
    "softness": (0, 100),
    "depth": (0, 100),
    "width": (0, MAX_WIDTH),
}


@dataclass(frozen=True, slots=True)
class Motion:
    """How a native effect moves. Solid ignores all of it.

    A new strip begins with what looked smooth on real bulbs: a tick of one second, and a fade that
    takes all of it. Raises ``ValueError`` for a value that does not exist.
    """

    seconds_per_spot: float = 1.0  # a tick, in which a colour goes from one lamp to the next
    direction: str = FORWARD
    intensity: float = 0  # how sharply a lamp changes: 0 is a glide, and 255 is a snap
    softness: float = 100  # percent
    depth: float = 80  # percent of the light that is missing between two crests
    width: float = 0  # spots; 0 leaves it to the effect

    def __post_init__(self) -> None:
        """Check every value."""
        for name, (low, high) in LIMITS.items():
            value = getattr(self, name)
            number = isinstance(value, int | float) and not isinstance(value, bool)
            if not number or not low <= value <= high:
                raise ValueError(f"{name} must be a number from {low} to {high}")
        if self.direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {', '.join(DIRECTIONS)}")


# --- a tick ---------------------------------------------------------------------------------------

SHARPEST = 0.3  # seconds that a fade takes at the highest intensity: a snap with a soft edge
# No tick is shorter than this. A light, or the strip as a whole, gets brighter and darker again at
# most once in a tick, and no second touches more than three of these ticks. So there never are more
# than three flashes in it, and that is the limit. docs/adr/0025 has what was counted.
SHORTEST_TICK = 0.5


def transition_for(intensity: float, tick: float) -> float:
    """Return how many seconds of a tick a lamp fades.

    That is the whole tick at the intensity 0, and 0.3 seconds at 255. Between the two, it gets
    shorter evenly. It never is longer than the tick, so a lamp is there when its next command
    comes.
    """
    sharpest = min(SHARPEST, tick)
    return tick - (tick - sharpest) * intensity / MAX_INTENSITY


class Look(NamedTuple):
    """What a lamp has to show at the end of a tick.

    However little light it has, a lamp stays on. Only ``DARK`` switches it off.
    """

    color: RGB  # at full value; how bright it is belongs into the light
    light: float | None = None  # a part of the strip's brightness, 0-1; None leaves that alone

    @property
    def dark(self) -> bool:
        """Whether the lamp gives no light at all. Black is no colour, so that is what says it."""
        return self.color == BLACK

    @property
    def shown(self) -> RGB:
        """The colour with its light, for a picture."""
        whole = self.light is None or self.dark
        return self.color if whole else dimmed(self.color, self.light or 0.0)


DARK = Look(BLACK, 0.0)  # what a lamp shows that is off

# What the first two colours of a strip are as long as nobody has chosen any: those of a new one, or
# none at all. Up to 0.10.0, a new strip was orange, and many of them have saved that.
NOT_CHOSEN = (Settings().colors[:2], (RGB(255, 160, 0), BLACK), (BLACK, BLACK))


@dataclass(frozen=True, slots=True)
class NativeSpec:
    """A registered native effect: the function that draws it, and what it declares."""

    code: str
    name: str
    look: Callable[["Course", int, int], Look]  # of a lamp in a tick, both counted from 0
    controls: Mapping[str, str]  # those that matter to it, and what each of them is for
    default_palette: int  # the ID of the palette that "Default" stands for; see Course.palette
    directions: tuple[str, ...]  # in which it can run
    ring: int  # how many colours, equally far apart, it takes from its palette; 0 if it does not
    closed: bool  # the last colour of the palette is followed by its first one


@dataclass(frozen=True, slots=True, kw_only=True)
class Course:
    """A native effect on one strip, with all that stays the same until something is changed.

    An effect may look at nothing else. There is nothing here about the lamps, except how many there
    are: what they can do is a matter of the engine.
    """

    spec: NativeSpec = field(kw_only=False)
    settings: Settings = field(default=Settings(), kw_only=False)
    motion: Motion = field(default=Motion(), kw_only=False)
    length: int = 1  # the lamps of the strip
    speed: float = 1.0  # the master speed of the strip
    seed: int = 0

    tick: float = field(init=False)  # how many seconds a tick lasts,
    transition: float = field(init=False)  # and for how many of them a lamp fades

    def __post_init__(self) -> None:
        """Work out the pace: the one that was asked for, unless lamps could flash too often.

        It is in whole tenths of a second, like the pace that people choose. Most lamps count the
        seconds of a fade in tenths too. In a tick of 0.67 seconds they could not fade up to its
        end, and would stand still for a moment each time.
        """
        tick = max(round(self.motion.seconds_per_spot / self.speed, 1), SHORTEST_TICK)
        object.__setattr__(self, "tick", tick)
        object.__setattr__(self, "transition", transition_for(self.motion.intensity, tick))

    # --- for the engine ---------------------------------------------------------------------------

    def look(self, lamp: int, tick: int) -> Look | None:
        """Return what a lamp shows at the end of a tick; None if the effect has not come to it."""
        return self.spec.look(self, lamp, tick) if tick >= self.place(lamp) else None

    @property
    def load(self) -> float:
        """The commands a second for all lamps together, if every one of them gets its own."""
        return self.length / self.tick

    @property
    def places(self) -> int:
        """In how many ticks the first colour comes to all lamps."""
        halves = self.direction in (CENTER_OUT, EDGES_IN)  # both of them at the same time
        return (self.length + 1) // 2 if halves else self.length

    # --- for the effects --------------------------------------------------------------------------

    @property
    def direction(self) -> str:
        """The direction in which the effect runs: forward if it does not know another one."""
        wanted = self.motion.direction
        return wanted if wanted in self.spec.directions else FORWARD

    def place(self, lamp: int) -> int:
        """Return in which tick the first colour comes to a lamp."""
        last = self.length - 1
        from_center = int(abs(lamp - last / 2))
        match self.direction:
            case "backward":
                return last - lamp
            case "center_out":
                return from_center
            case "edges_in":
                return last // 2 - from_center
        return lamp

    def passed(self, lamp: int, tick: int) -> int:
        """Return how many colours have passed a lamp before this tick.

        A lamp has the colour now that the one before it had a tick ago. Back and forth, the wave
        turns round once it has been everywhere with all of its colours, and takes them back.
        """
        if self.direction == BACK_AND_FORTH:
            way = max(self.spec.ring, self.length)
            tick = way - abs(way - tick % (2 * way))
        return tick - self.place(lamp)

    @property
    def palette(self) -> int:
        """The palette that the effect takes its colours from.

        "Default" stands for the one that the effect has declared. But an effect can have declared
        the first two colours of the strip as well. Then it stands for these, as soon as somebody
        has chosen any.
        """
        own = {"palette", "color1", "color2"} <= self.spec.controls.keys()
        if own and self.settings.colors[:2] not in NOT_CHOSEN:
            return self.settings.palette or Meta.COLORS_1_AND_2
        return self.settings.palette or self.spec.default_palette

    def color(self, number: int) -> RGB:
        """Return a colour of the ring, which goes on and on, at full value."""
        rounds, which = divmod(number, self.spec.ring)
        return ring(self._stops(rounds), self.spec.ring, closed=self.spec.closed)[which]

    def pool(self, number: int) -> tuple[RGB, ...]:
        """Return the colours that chance can choose from in the place of one of the ring.

        Each of them is there once. If the palette is made of the strip's own colours, they are
        these, without black and without what is between them. If not, they are those of the ring.
        """
        stops = self._stops(number // self.spec.ring)
        if Meta.COLOR_1 <= self.palette <= Meta.COLORS_ONLY:
            return different(tuple(stop.color for stop in stops))
        return different(ring(stops, self.spec.ring, closed=self.spec.closed))

    def along(self, position: float) -> Stop:
        """Return what the palette has at a place, 0-1: a colour, and how much light."""
        return along(self._stops(0), position)

    def random(self, *key: int) -> float:
        """Return a number that is left to chance, from 0 up to 1. It is the same for a key."""
        return Random(self.seed)(*key)

    def _stops(self, number: int) -> Stops:
        """Return the palette. "* Random Cycle" is another one in every round."""
        number = number if self.palette == Meta.RANDOM_CYCLE else 0
        return _lights(self.palette, self.settings.colors, self.seed, number, self.spec.closed)


@lru_cache(maxsize=256)
def _lights(palette: int, colors: Colors, seed: int, number: int, closed: bool) -> Stops:
    return lighted(stops_of(palette, colors, Random(~seed), number, closed=closed), closed=closed)


# --- the registry ---------------------------------------------------------------------------------

# What the auroras have behind their names. The plain ones belong to effects of WLED, which FauxLed
# had once (ADR 0020).
SUFFIX = " (native)"

_CONTROLS = {*Settings.__dataclass_fields__, *Motion.__dataclass_fields__}
_registry: dict[str, NativeSpec] = {}


def native[LookT: Callable[[Course, int, int], Look]](
    name: str,
    *,
    controls: Mapping[str, str],
    default_palette: str = "* Color 1",
    directions: tuple[str, ...] = DIRECTIONS,
    ring: int = 0,
    closed: bool = True,
) -> Callable[[LookT], LookT]:
    """Register a function as a native effect; ``NativeSpec`` explains what it has to declare."""
    code = f"FAUXLED_{name.removesuffix(SUFFIX).upper().replace(' ', '_')}"
    palettes = {palette.name: palette.index for palette in load_palettes()}
    if code in _registry:
        raise ValueError(f"{name} is already registered")
    if default_palette not in palettes:
        raise ValueError(f"there is no palette {default_palette!r}")
    for kind, given, known in (
        ("control", controls, _CONTROLS),
        ("direction", directions, DIRECTIONS),
    ):
        for one in given:
            if one not in known:
                raise ValueError(f"there is no {kind} {one!r}")
    if not {"seconds_per_spot", "intensity"} <= controls.keys():
        raise ValueError(f"{name} has to have a pace and an intensity")

    def register(function: LookT) -> LookT:
        _registry[code] = NativeSpec(
            code=code,
            name=name,
            look=function,
            controls=dict(controls),
            default_palette=palettes[default_palette],
            directions=directions,
            ring=ring,
            closed=closed,
        )
        return function

    return register


def registered() -> dict[str, NativeSpec]:
    """Return the native effects registered so far by code, in the order of their names."""
    return dict(sorted(_registry.items(), key=lambda item: item[1].name))
