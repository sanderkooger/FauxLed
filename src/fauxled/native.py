"""The API of native effects, which consist of fades instead of frames.

A bulb that takes half a second to answer cannot show an effect frame by frame, but it can fade by
itself. So a native effect is a path of colours that slides past the lamps. It is made of straight
edges, which are joined at knots. A lamp gets one command for every knot that reaches it: fade to
the colour of the next one, and arrive together with it. It keeps a colour without any command.

Places and times are counted in spots, the steps from one lamp to the next. The phase is how many
spots the path has moved so far. An effect is a pure function from a lamp and a phase to the edge
that the lamp is on; ``fauxled.planner`` turns that into fades. docs/adr/0014 has the reasons.
"""

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from math import ceil
from typing import Any, NamedTuple

from fauxled.color import RGB, mix
from fauxled.effect import Settings
from fauxled.manifest import load_effects, load_palettes
from fauxled.palette import CYCLE_MS, Wrap, sampler
from fauxled.rng import Random

# --- what a user can set besides WLED's controls --------------------------------------------------

FORWARD, BACKWARD, CENTER_OUT, EDGES_IN, BACK_AND_FORTH = DIRECTIONS = (
    "forward",
    "backward",
    "center_out",
    "edges_in",
    "back_and_forth",
)
MIN_SECONDS, MAX_SECONDS = 0.1, 60.0  # that a colour takes from one spot to the next


@dataclass(frozen=True, slots=True)
class Motion:
    """How a native effect moves. WLED has no such controls, and its effects ignore them.

    Raises ``ValueError`` for a value that does not exist.
    """

    seconds_per_spot: float = 4.0
    direction: str = FORWARD

    def __post_init__(self) -> None:
        """Check both values."""
        seconds = self.seconds_per_spot
        if (
            isinstance(seconds, bool)
            or not isinstance(seconds, int | float)
            or not MIN_SECONDS <= seconds <= MAX_SECONDS
        ):
            raise ValueError(
                f"seconds_per_spot must be a number from {MIN_SECONDS} to {MAX_SECONDS}"
            )
        if self.direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {', '.join(DIRECTIONS)}")


# --- what lamps and networks can take -------------------------------------------------------------

# The most commands a second for all lamps together. Five bulbs on Thread have carried 7.5; what is
# too much for a network, nobody has measured yet.
BUDGET = 5.0
USUAL_BUSY = 0.6  # the seconds that a lamp takes to answer, until its own time is known
# A fade is this much longer than the slowest answers, so that the lamp is free when it ends. All in
# seconds: the shortest one until enough answers were measured, and the shortest one ever.
_MARGIN = 1.5
_UNMEASURED = 1.0
_SHORTEST = 0.5
_ENOUGH = 10  # answers
# Over fewer spots than this, nobody can see which way a wave runs.
_LEAST_WAVE = 4


def shortest_fade(times: Collection[float]) -> float:
    """Return how many seconds a fade has to last at least.

    ``times`` is how long the lamps took to answer lately. One time in ten may be longer than what
    counts here: a stall is made up for by the planner, and must not slow down everything else.
    """
    if len(times) < _ENOUGH:
        return _UNMEASURED
    slow = sorted(times)[ceil(0.9 * len(times)) - 1]
    return max(_MARGIN * slow, _SHORTEST)


# --- what an effect is made of --------------------------------------------------------------------


class Edge(NamedTuple):
    """A straight piece of the path, on which a lamp goes evenly from one colour to another."""

    start: float  # the phase at which the knot behind has reached the lamp
    end: float  # and that at which the next one will; infinite for a path that stands still
    origin: RGB
    target: RGB

    def at(self, phase: float) -> RGB:
        """Return the colour of the lamp at a phase on this edge."""
        if self.origin == self.target:
            return self.target
        return mix(self.origin, self.target, (phase - self.start) / (self.end - self.start))


class Pass(NamedTuple):
    """The moment at which a light that runs along the strip is at a lamp."""

    phase: int
    number: int  # of the pass: how often the light has set out before


def glow(color: RGB) -> RGB:
    """Return the faintest light that a lamp can give, in about the hue of a colour.

    It stands for darkness, because a lamp that is told to go dark switches off. It is also what is
    left of a colour if a lamp only turns down its brightness.
    """
    top = max(color)
    return RGB(*(round(channel / top) for channel in color)) if top else RGB(1, 1, 1)


def lit(color: RGB) -> RGB:
    """Return a colour as it is, but a glow instead of black."""
    return color if max(color) else glow(color)


@dataclass(frozen=True, slots=True)
class NativeSpec:
    """A registered native effect: the function that draws it, and what it declares."""

    code: str
    name: str
    edge: Callable[["Course", int, float], Edge]  # that a lamp, counted from 0, is on at a phase
    controls: Mapping[str, str]  # those that matter to it, and what each of them is for
    default_palette: int  # the ID of the palette that "Default" stands for
    channels: frozenset[str]  # what its fades change: "color", "brightness" or both
    directions: tuple[str, ...]  # in which it can run; none if it stands still
    knots: int  # the least number of them in a wave
    fades: int | None  # how many each lamp makes in a wave; None is one for every knot
    moving: int | None  # how many places are in motion for each spot of an edge; None is all lamps
    least: int  # the number of lamps that it needs

    @property
    def still(self) -> bool:
        """Whether nothing moves once every lamp has its colour."""
        return not self.directions

    @property
    def presets(self) -> Mapping[str, Any]:
        """The settings that come with the effect. A native one leaves them all as they are."""
        return {}


@dataclass(frozen=True, slots=True, kw_only=True)
class Course:
    """A native effect on one strip, with all that stays the same until something is changed.

    An effect may look at nothing else. What it needs to know of the lamps and the network follows
    from the first group of fields, and is worked out once: how far apart the knots have to be.
    """

    spec: NativeSpec = field(kw_only=False)
    settings: Settings = field(default=Settings(), kw_only=False)
    motion: Motion = field(default=Motion(), kw_only=False)
    length: int = 1  # the lamps of the strip
    speed: float = 1.0  # the master speed of the strip
    shortest: float = _UNMEASURED  # the seconds that a fade has to last at least
    seed: int = 0
    wrap: Wrap = Wrap.IF_MOVING

    seconds_per_spot: float = field(init=False)  # as it is, which can be more than was asked for
    spots: int = field(init=False)  # from one knot to the next
    knots: int = field(init=False)  # in a wave

    def __post_init__(self) -> None:
        """Put the knots as close together as the lamps and the network allow.

        A lamp needs a fade that is long enough to answer meanwhile, and the network must not get
        more commands than its budget. If all lamps are in motion all the time, the knots move
        apart for that, so fewer colours are shown. If not, that would only set more lamps in
        motion. Then the effect gets slower.
        """
        spec, seconds = self.spec, self.motion.seconds_per_spot / self.speed
        if self.length < spec.least:
            raise ValueError(f"{spec.name} needs at least {spec.least} lamps")
        spots = 1
        if spec.moving is None:
            spots = _whole(self.length / (BUDGET * seconds))
        else:
            seconds = max(seconds, self._crowd(1) / BUDGET)
        spots = max(spots, _whole(self.shortest / seconds), 1)
        places = 1 + max(map(self.place, range(self.length)))
        knots = max(spec.knots, ceil(max(places, _LEAST_WAVE) / spots))
        object.__setattr__(self, "seconds_per_spot", seconds)
        object.__setattr__(self, "spots", spots)
        object.__setattr__(self, "knots", knots)

    # --- what follows from it ---------------------------------------------------------------------

    @property
    def period(self) -> int:
        """After how many spots a wave is over and the next one begins."""
        return self.knots * self.spots

    @property
    def turn(self) -> int:
        """After how many spots the path turns round, or 0 if it always runs the same way.

        A wave that sets all lamps in motion turns when all its colours were there. Any other one
        turns at the last lamp, or a little later on a short strip: every lamp must have had the
        time to go back to its ground.
        """
        if self.direction != BACK_AND_FORTH:
            return 0
        if self.spec.moving is None:
            return self.period
        return max(self.length - 1, self.spots + min(self.spots, self.length) - 1)

    @property
    def round(self) -> int:
        """After how many spots everything is where it was."""
        return 2 * self.turn or self.period

    @property
    def fade(self) -> float:
        """How many seconds a fade lasts, which is also the time between two commands to a lamp."""
        return self.spots * self.seconds_per_spot

    @property
    def peak(self) -> float:
        """The most commands a second, for all lamps together: when the most of them move."""
        return min(self.length, self._crowd(self.spots)) / self.fade

    @property
    def load(self) -> float:
        """The commands a second for all lamps together over a whole wave that runs one way.

        Back and forth, there are no more: a lamp between two knots waits while the wave turns.
        """
        fades = self.knots if self.spec.fades is None else self.spec.fades
        return self.length * fades / (self.period * self.seconds_per_spot)

    def _crowd(self, spots: int) -> int:
        """Return how many lamps are in motion on a long strip, if a fade takes so many spots."""
        if self.spec.moving is None:
            return self.length
        pairs = 2 if self.direction in (CENTER_OUT, EDGES_IN) else 1  # two lamps share a place
        return self.spec.moving * pairs * spots

    # --- for the effects --------------------------------------------------------------------------

    @property
    def direction(self) -> str:
        """The direction in which the path runs: forward if the effect does not know another one."""
        wanted = self.motion.direction
        return wanted if wanted in self.spec.directions else FORWARD

    def place(self, lamp: int) -> int:
        """Return after how many spots a wave reaches a lamp."""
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

    def palette(self, position: float, number: int = 0, *, moving: bool = False) -> RGB:
        """Return the colour at a position of the palette, from 0 to 1, and never black.

        ``moving`` closes the palette to a ring, as in WLED. ``number`` tells one wave from another:
        the palette "* Random Cycle" has new colours for each of them.
        """
        return lit(
            sampler(
                self.settings.palette or self.spec.default_palette,
                self.settings.colors,
                Random(~self.seed),
                (number + 0.5) * CYCLE_MS,
                self.wrap,
            )(position, moving=moving)
        )

    def wave(self, lamp: int, phase: float, color: Callable[[int, int], RGB]) -> Edge:
        """Return the edge of a lamp on a wave of colours, which has a knot after every ``spots``.

        ``color`` returns the colour of a knot, counted from 0 in its wave, and is also given the
        number of the wave. Back and forth, the colours come back in the opposite order.
        """

        def shade(knot: int, rounds: int) -> RGB:
            waves, knot = divmod(knot, self.knots)
            return color(knot, waves + rounds)

        spots, place, turn = self.spots, self.place(lamp), self.turn
        if not turn:
            knot = int((phase - place) // spots)
            start = place + knot * spots
            return Edge(start, start + spots, shade(knot, 0), shade(knot + 1, 0))

        # How far the wave has come is counted from the beginning of the strip, on the way back too.
        # There, the edges are passed from their far end to the near one.
        rounds, into = divmod(phase, 2 * turn)
        begin, back = int(rounds) * 2 * turn, into >= turn
        if back:
            knot = -int((into - 2 * turn + place) // spots) - 1
        else:
            knot = int((into - place) // spots)
        low, high = max(place + knot * spots, 0), min(place + (knot + 1) * spots, turn)
        # The wave turns between two knots, and then the lamp waits for the last one to come back.
        # At the beginning of the strip, that one belongs to the next round already.
        first, last = -(place // spots), (turn - place) // spots
        behind, ahead = max(knot, first), min(knot + 1, last)
        if not back:
            colors = shade(behind, 2 * int(rounds)), shade(ahead, 2 * int(rounds))
            return Edge(begin + low, begin + high, *colors)
        after = 2 * int(rounds) + 2
        colors = (
            shade(ahead, after if ahead == first else after - 2),
            shade(behind, after if behind == first else after - 2),
        )
        return Edge(begin + 2 * turn - high, begin + 2 * turn - low, *colors)

    def passes(self, lamp: int, phase: float) -> tuple[Pass, Pass]:
        """Return when a light that runs along the strip was at a lamp last, and comes next.

        Back and forth, every way is a pass of its own. Near the end where the light turns, a lamp
        has no time to go dark in between. So for such a lamp, both visits belong to the new one.
        """
        place, turn = self.place(lamp), self.turn
        if not turn:
            number = int((phase - place) // self.period)
            start = place + number * self.period
            return Pass(start, number), Pass(start + self.period, number + 1)
        begin = int(phase // (2 * turn)) * 2 * turn
        visits = [begin + at for at in (-place, place, 2 * turn - place, 2 * turn + place)]
        last, coming = max(v for v in visits if v <= phase), min(v for v in visits if v > phase)
        ahead = self.spots - 1
        return Pass(last, (last + ahead) // turn), Pass(coming, (coming + ahead) // turn)

    def rest(self, start: int, end: int, phase: float, color: RGB) -> Edge:
        """Return a part of a time in which a lamp keeps its colour.

        No part is longer than a fade. So a lamp that missed the last one is not left waiting.
        """
        start += int((phase - start) // self.spots) * self.spots
        return Edge(start, min(start + self.spots, end), color, color)

    def carry(self, old: "Course", phase: float) -> float:
        """Return the phase at which this course goes on if another one had come to ``phase``.

        If all lamps are in motion, the wave keeps its place in the palette. If not, the light stays
        at the lamp where it is.
        """
        if (self.period, self.turn) == (old.period, old.turn):
            return phase
        rounds, front = divmod(phase, old.round)
        returns = 0 < old.turn < front
        if returns:
            front = old.round - front
        if self.spec.moving is None:
            front *= self.period / old.period
        else:
            front = min(front, self.turn or self.period)
        if returns and self.turn:
            front = self.round - front
        return rounds * self.round + front


def _whole(number: float) -> int:
    """Return the next whole number, but forgive what is left of a rounding error."""
    return ceil(number - 1e-9)


# --- the registry ---------------------------------------------------------------------------------

_CONTROLS = {*Settings.__dataclass_fields__, *Motion.__dataclass_fields__}
_CHANNELS = {"color", "brightness"}
_registry: dict[str, NativeSpec] = {}


def native[EdgeT: Callable[[Course, int, float], Edge]](
    name: str,
    *,
    controls: Mapping[str, str],
    channels: Collection[str],
    default_palette: str = "* Color 1",
    directions: tuple[str, ...] = DIRECTIONS,
    knots: int = 3,
    fades: int | None = None,
    moving: int | None = None,
    least: int = 1,
) -> Callable[[EdgeT], EdgeT]:
    """Register a function as a native effect; ``NativeSpec`` explains what it has to declare.

    The name must not be one of WLED's, in any case: whoever asks for an effect gets one of the two.
    """
    code = f"FAUXLED_{name.upper().replace(' ', '_')}"
    palettes = {palette.name: palette.index for palette in load_palettes()}
    if name.casefold() in (entry.name.casefold() for entry in load_effects()):
        raise ValueError(f"WLED has an effect called {name}")
    if code in _registry:
        raise ValueError(f"{name} is already registered")
    if default_palette not in palettes:
        raise ValueError(f"there is no palette {default_palette!r}")
    for kind, given, known in (
        ("control", controls, _CONTROLS),
        ("channel", channels, _CHANNELS),
        ("direction", directions, DIRECTIONS),
    ):
        for one in given:
            if one not in known:
                raise ValueError(f"there is no {kind} {one!r}")

    def register(function: EdgeT) -> EdgeT:
        _registry[code] = NativeSpec(
            code=code,
            name=name,
            edge=function,
            controls=dict(controls),
            default_palette=palettes[default_palette],
            channels=frozenset(channels),
            directions=directions,
            knots=knots,
            fades=fades,
            moving=moving,
            least=least,
        )
        return function

    return register


def registered() -> dict[str, NativeSpec]:
    """Return the native effects registered so far by code, in the order of their names."""
    return dict(sorted(_registry.items(), key=lambda item: item[1].name))
