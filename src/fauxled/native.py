"""The API of native effects, which consist of fades instead of frames.

A bulb that takes half a second to answer cannot show an effect frame by frame, but it can fade by
itself. So a native effect is a path of colours that slides past the lamps. It is made of straight
edges, which are joined at knots. A lamp gets one command for every knot that reaches it: fade to
the colour of the next one, and arrive together with it. It keeps a colour without any command.

Places and times are counted in spots, the steps from one lamp to the next. The phase is how many
spots the path has moved so far. An effect is a pure function from a lamp and a phase to the edge
that the lamp is on; ``fauxled.planner`` turns that into fades. docs/adr/0014 has the reasons, and
docs/adr/0018 what the effects have in common.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from math import ceil, floor, inf
from typing import Any, NamedTuple

from fauxled.color import RGB, WHITE, ColorTemperature, mix, temperature_to_rgb
from fauxled.compiler import Knot, Stop, Stops, changes, compiled, gaps, lighted
from fauxled.effect import PREFIX, Settings
from fauxled.manifest import load_effects, load_palettes
from fauxled.palette import CYCLE_MS, Colors, Meta, Sampler, Wrap, sampler
from fauxled.rng import Random

# --- what a user can set besides WLED's controls --------------------------------------------------

FORWARD, BACKWARD, CENTER_OUT, EDGES_IN, BACK_AND_FORTH = DIRECTIONS = (
    "forward",
    "backward",
    "center_out",
    "edges_in",
    "back_and_forth",
)
ONE_WAY = DIRECTIONS[:4]  # for a path that cannot run back
MIN_SECONDS, MAX_SECONDS = 0.1, 60.0  # that a colour takes from one spot to the next
MAX_WIDTH = 100  # spots

# The numbers among these controls, and from where to where each of them goes.
LIMITS: Mapping[str, tuple[float, float]] = {
    "seconds_per_spot": (MIN_SECONDS, MAX_SECONDS),
    "softness": (0, 100),
    "depth": (0, 100),
    "width": (0, MAX_WIDTH),
}


@dataclass(frozen=True, slots=True)
class Motion:
    """How a native effect moves. WLED has no such controls, and its effects ignore them.

    Raises ``ValueError`` for a value that does not exist.
    """

    seconds_per_spot: float = 4.0
    direction: str = FORWARD
    softness: float = 100  # percent of the time between two crests in which a lamp does not rest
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
USUAL_WHITES = 2700, 6500  # in kelvins; what most lamps with an adjustable white can show
LONGEST = 60.0  # seconds that a lamp is left on its own; a longer fade is told in parts
# Over fewer spots than this, nobody can see which way a wave runs.
_LEAST_WAVE = 4
# The parts of a spot. Every knot lies on a whole one, so edges join without any rounding error.
STEPS = 1024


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

type Tint = RGB | ColorTemperature  # what a lamp can be told: a colour, or a kind of white


def seen(tint: Tint) -> RGB:
    """Return the colour that a lamp has, also if that is a kind of white."""
    return tint if isinstance(tint, RGB) else temperature_to_rgb(tint).color


class Edge(NamedTuple):
    """A straight piece of the path, on which a lamp goes evenly from one colour to another."""

    start: float  # the phase at which the knot behind has reached the lamp
    end: float  # and that at which the next one will; infinite for a path that stands still
    origin: Tint
    target: Tint  # of the same kind

    def at(self, phase: float) -> Tint:
        """Return the colour of the lamp at a phase on this edge."""
        origin, target = self.origin, self.target
        if origin == target or phase >= self.end:
            return target
        if phase <= self.start:
            return origin
        part = (phase - self.start) / (self.end - self.start)
        if isinstance(origin, RGB):
            assert isinstance(target, RGB)
            return mix(origin, target, part)
        assert isinstance(target, ColorTemperature)
        return ColorTemperature.from_mired(origin.mired + (target.mired - origin.mired) * part)


class Pass(NamedTuple):
    """The moment at which a light that runs along the strip is at a lamp."""

    phase: int
    number: int  # of the pass: how often the light has set out before


def dimmed(color: RGB, light: float) -> RGB:
    """Return a colour with a part of its light, 0-1, and in the same hue. It never goes dark."""
    top = max(color)
    level = max(round(top * light), 1) if top else 0
    return RGB(*(round(channel * level / top) for channel in color)) if top else RGB(1, 1, 1)


class UnfitError(ValueError):
    """An effect does not suit a strip. ``why`` is "few" or "many" lamps, or "white"."""

    def __init__(self, spec: "NativeSpec", why: str) -> None:
        """Say what is wrong in words, too."""
        self.spec, self.why = spec, why
        needs = {
            "few": f"needs at least {spec.least} lamps",
            "many": f"is for {spec.most} lamps at most",
            "white": "needs lamps with an adjustable white",
        }
        super().__init__(f"{spec.name} {needs[why]}")


@dataclass(frozen=True, slots=True)
class NativeSpec:
    """A registered native effect: the function that draws it, and what it declares."""

    code: str
    name: str
    edge: Callable[["Course", int, float], Edge]  # that a lamp, counted from 0, is on at a phase
    controls: Mapping[str, str]  # those that matter to it, and what each of them is for
    default_palette: int  # the ID of the palette that "Default" stands for
    channels: frozenset[str]  # what its fades change, of "color", "brightness" and "temperature"
    directions: tuple[str, ...]  # in which it can run; none if it does not run along the strip
    # What decides how many commands it needs:
    knots: int  # how many fades fit into a wave at least, one after another
    fades: int | None  # how many a lamp makes in a wave; None is one for every knot of the palette
    passing: bool  # only the lamps near a light that runs along the strip are in motion
    along: bool  # a wave is never shorter than the strip
    once: bool  # there is only one wave, and then it stands still
    slow: int  # the least spots that a fade takes, as long as that is no more than a minute
    ramp: Callable[["Course"], float] | None  # how many it should take, if the lamps allow it
    # How it uses the palette:
    follows: bool  # its path is the palette, with all its knots
    closed: bool  # the end of the palette blends into its beginning
    grain: float | None  # the least part of the palette between two knots; None if it needs none
    least: int  # the fewest lamps that it makes sense on
    most: float  # and the most

    @property
    def still(self) -> bool:
        """Whether nothing moves once every lamp has its colour."""
        return self.fades == 0

    @property
    def white(self) -> bool:
        """Whether it is made of whites, which only lamps with an adjustable white can show."""
        return "temperature" in self.channels

    @property
    def presets(self) -> Mapping[str, Any]:
        """The settings that come with the effect. A native one leaves them all as they are."""
        return {}

    def check(self, length: int, whites: tuple[int, int] | None) -> None:
        """Raise ``UnfitError`` if so many lamps, or lamps with such a white, cannot show it."""
        if length < self.least:
            raise UnfitError(self, "few")
        if length > self.most:
            raise UnfitError(self, "many")
        if self.white and whites is None:
            raise UnfitError(self, "white")


@dataclass(frozen=True, slots=True, kw_only=True)
class Course:
    """A native effect on one strip, with all that stays the same until something is changed.

    An effect may look at nothing else. What it needs to know of the lamps and the network follows
    from the first group of fields, and is worked out once: how long a fade lasts, how long a wave
    is, and which knots of the palette there is time for.
    """

    spec: NativeSpec = field(kw_only=False)
    settings: Settings = field(default=Settings(), kw_only=False)
    motion: Motion = field(default=Motion(), kw_only=False)
    length: int = 1  # the lamps of the strip
    speed: float = 1.0  # the master speed of the strip
    shortest: float = _UNMEASURED  # the seconds that a fade has to last at least
    seed: int = 0
    wrap: Wrap = Wrap.IF_MOVING
    whites: tuple[int, int] = USUAL_WHITES  # the warmest and the coolest that all its lamps have

    seconds_per_spot: float = field(init=False)  # as it is, which can be more than was asked for
    spots: int = field(init=False)  # the whole spots in which a fade fits, and which it may take
    period: int = field(init=False)  # after how many spots a wave is over and the next one begins
    ramp: float = field(init=False)  # the spots that its shortest fade takes
    knots: tuple[Knot, ...] = field(init=False)  # those of the palette, or none if it needs none
    fades: int = field(init=False)  # how many a lamp makes in a wave

    def __post_init__(self) -> None:
        """Make the fades as short as the lamps and the network allow, and no shorter.

        A lamp needs a fade that is long enough to answer meanwhile, and the network must not get
        more commands than its budget. If all lamps are in motion all the time, the fades take
        longer for that. If not, that would only set more lamps in motion. Then the effect gets
        slower.
        """
        spec, seconds = self.spec, self.motion.seconds_per_spot / self.speed
        spec.check(self.length, self.whites)
        fades, needed = spec.knots if spec.fades is None else spec.fades, self.shortest
        if spec.passing:
            seconds = max(seconds, fades * self._pairs / BUDGET)
        else:
            needed = max(needed, self.length * fades / (spec.knots * BUDGET))
        spots = max(_whole(needed / seconds), min(spec.slow, floor(LONGEST / seconds)), 1)
        places = 1 + max(map(self.place, range(self.length)))
        period = spec.knots * spots
        if spec.along:
            period = max(period, places, _LEAST_WAVE)
        object.__setattr__(self, "seconds_per_spot", seconds)
        object.__setattr__(self, "spots", spots)
        object.__setattr__(self, "period", period + (places - 1 if spec.once else 0))
        ramp = self.lasting(spots if spec.ramp is None else spec.ramp(self))
        knots = self._knots(period)
        if spec.follows:
            size, longest = period * STEPS, self.longest * STEPS
            fades = changes(knots, size, longest, closed=spec.closed)
            lengths = gaps(knots, size, closed=spec.closed) or [size]
            ramp = min(gap / max(ceil(gap / longest), 1) for gap in lengths) / STEPS
        object.__setattr__(self, "ramp", ramp)
        object.__setattr__(self, "knots", knots)
        object.__setattr__(self, "fades", fades)

    def _knots(self, spots: int) -> tuple[Knot, ...]:
        """Compile the palette, which is so many spots long if the path follows it."""
        stops = self._stops(0)
        if self._by_chance:
            stops = tuple(Stop(at, color) for (at, *_), color in zip(stops, _UNLIKE, strict=True))
        knots = self._compiled(stops, spots)
        return tuple(knot._replace(color=self._stops(0)[knot.kept].color) for knot in knots)

    def _compiled(self, stops: Stops, spots: int) -> tuple[Knot, ...]:
        spec = self.spec
        if spec.follows:
            steps, budget = spots * STEPS, BUDGET * spots * self.seconds_per_spot / self.length
            return compiled(
                stops,
                steps,
                closed=spec.closed,
                floor=round(self.quick * STEPS),
                longest=self.longest * STEPS,
                most=min(budget + 1e-9, inf if spec.fades is None else spec.fades),
                least=spec.knots if spec.closed else 1,
            )
        if spec.grain is None:
            return ()
        knots = compiled(stops, STEPS, closed=spec.closed, floor=ceil(spec.grain * STEPS))
        if not spec.closed:
            return knots
        # Its colours come one after another, so there is no use for the same one twice in a row.
        others = (knot for i, knot in enumerate(knots) if knot.color != knots[i - 1].color)
        return tuple(others) or knots[:1]

    # --- what follows from it ---------------------------------------------------------------------

    @property
    def quick(self) -> float:
        """The spots that the shortest fade takes."""
        return _whole(self.shortest / self.seconds_per_spot * STEPS) / STEPS

    @property
    def longest(self) -> float:
        """The spots that a lamp is left on its own."""
        return max(floor(LONGEST / self.seconds_per_spot * STEPS + 1e-9) / STEPS, self.quick)

    @property
    def turn(self) -> int:
        """After how many spots the path turns round, or 0 if it always runs the same way.

        A wave that sets all lamps in motion turns when all its colours were there. Any other one
        turns at the last lamp, or a little later on a short strip: every lamp must have had the
        time to go back to its ground.
        """
        if self.direction != BACK_AND_FORTH:
            return 0
        if not self.spec.passing:
            return self.period
        return max(self.length - 1, self.spots + min(self.spots, self.length) - 1)

    @property
    def round(self) -> int:
        """After how many spots everything is where it was."""
        return 2 * self.turn or self.period

    @property
    def fade(self) -> float:
        """How many seconds the shortest fade lasts that a lamp makes."""
        return self.ramp * self.seconds_per_spot

    @property
    def load(self) -> float:
        """The commands a second for all lamps together over a whole wave that runs one way.

        Back and forth, there are no more: a lamp between two knots waits while the wave turns.
        """
        return self.length * self.fades / (self.period * self.seconds_per_spot)

    @property
    def _pairs(self) -> int:
        """How many lamps are equally far along the path."""
        return 2 if self.direction in (CENTER_OUT, EDGES_IN) else 1

    # --- for the planner --------------------------------------------------------------------------

    def edge(self, lamp: int, phase: float) -> Edge:
        """Return the edge that a lamp is on, or the part of it that the lamp is told at once.

        No lamp is left on its own for more than a minute. While it rests, it needs no command, but
        it may have been late. So a rest has short parts, and the lamp is back at the end of one.
        """
        edge = self.spec.edge(self, lamp, phase)
        length = edge.end - edge.start
        most = self.spots if edge.origin == edge.target else self.longest
        if length <= most or length == inf:
            return edge
        parts, steps = ceil(length / most), round(length * STEPS)
        ends = [edge.start + steps * part // parts / STEPS for part in range(parts + 1)]
        part = min(max(bisect_right(ends, phase), 1), parts)
        start, end = ends[part - 1 : part + 1]
        return Edge(start, end, edge.at(start), edge.at(end))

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
        if self.spec.passing:
            front = min(front, self.turn or self.period)
        else:
            front *= self.period / old.period
        if returns and self.turn:
            front = self.round - front
        return rounds * self.round + front

    # --- for the effects --------------------------------------------------------------------------

    @property
    def direction(self) -> str:
        """The direction in which the path runs: forward if the effect does not know another one."""
        wanted = self.motion.direction
        return wanted if wanted in self.spec.directions else FORWARD

    @property
    def random(self) -> Random:
        """Chance, which always decides the same for the seed of a strip."""
        return Random(self.seed)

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

    def lasting(self, spots: float) -> float:
        """Return how many spots a fade takes that should take so many.

        That is never less than the lamps need, nor more than a minute.
        """
        return min(max(round(spots * STEPS) / STEPS, self.quick), self.longest)

    def palette(self, position: float, number: int = 0) -> RGB:
        """Return the colour at a position of the palette, from 0 to 1, and never black.

        ``number`` tells one time from another: the palette "* Random Cycle" has new colours for
        each of them.
        """
        return _sampled(self._stops(number, closed=False), self.wrap)(position)

    def color(self, knot: int, number: int = 0) -> RGB:
        """Return the colour of a knot of the palette, in one of its waves."""
        return self._stops(number)[self.knots[knot].kept].color

    def shade(self, number: int) -> RGB:
        """Return the colour of a pass: that of the next knot which is not dark."""
        lights = [knot for knot, (_, color, _) in enumerate(self.knots) if max(color) > 1] or [0]
        rounds, which = divmod(number, len(lights))
        return self.color(lights[which], rounds)

    def along(self, position: float) -> RGB:
        """Return the colour part of the way (0-1) along the compiled palette."""
        place, knots = position * STEPS, self.knots
        ahead = min(bisect_right([knot.place for knot in knots], place), len(knots) - 1)
        if place >= knots[-1].place or not ahead:
            return knots[-1 if ahead else 0].color
        one, other = knots[ahead - 1], knots[ahead]
        return mix(one.color, other.color, (place - one.place) / (other.place - one.place))

    @property
    def _by_chance(self) -> bool:
        """Whether the palette is "* Random Cycle", which has other colours for every wave."""
        return (self.settings.palette or self.spec.default_palette) == Meta.RANDOM_CYCLE

    def _stops(self, number: int, *, closed: bool | None = None) -> Stops:
        """Return the palette without any black, as it is for one of the waves."""
        return _lights(
            self.settings.palette or self.spec.default_palette,
            self.settings.colors,
            self.seed,
            number if self._by_chance else 0,
            self.wrap,
            self.spec.closed if closed is None else closed,
        )

    def wave(
        self, lamp: int, phase: float, places: Sequence[float], color: Callable[[int, int], Tint]
    ) -> Edge:
        """Return the edge of a lamp on a wave that has its knots at ``places``, in spots.

        ``color`` returns the colour of a knot, counted from 0 in its wave, and is also given the
        number of the wave. Back and forth, the colours come back in the opposite order.
        """
        period, count = self.period, len(places)

        def at(knot: int) -> float:
            """Return how far behind the front a knot is, counted from the first wave."""
            waves, knot = divmod(knot, count)
            return waves * period + places[knot]

        def shade(knot: int, rounds: int) -> Tint:
            waves, knot = divmod(knot, count)
            return color(knot, waves + rounds)

        def reached(spots: float, *, before: bool = False) -> int:
            """Return how many knots there are up to here, or ``before`` this very place."""
            waves = floor(spots / period)
            search = bisect_left if before else bisect_right
            return waves * count + search(places, spots - waves * period)

        place, turn = self.place(lamp), self.turn
        if not turn:
            ahead = reached(phase - place)
            start, end = place + at(ahead - 1), place + at(ahead)
            return Edge(start, end, shade(ahead - 1, 0), shade(ahead, 0))

        # How far the wave has come is counted from the beginning of the strip, on the way back too.
        # There, the edges are passed from their far end to the near one.
        rounds, into = divmod(phase, 2 * turn)
        begin, back = int(rounds) * 2 * turn, into >= turn
        ahead = reached((2 * turn - into if back else into) - place, before=back)
        low, high = max(place + at(ahead - 1), 0), min(place + at(ahead), turn)
        # The wave turns between two knots, and then the lamp waits for the last one to come back.
        # At the beginning of the strip, that one belongs to the next round already.
        first, last = reached(-place, before=True), reached(turn - place) - 1
        behind, ahead = max(ahead - 1, first), min(ahead, last)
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


@lru_cache(maxsize=256)
def _lights(
    palette: int, colors: Colors, seed: int, number: int, wrap: Wrap, closed: bool
) -> Stops:
    ready = sampler(palette, colors, Random(~seed), (number + 0.5) * CYCLE_MS, wrap)
    stops = tuple(Stop(position, color) for position, color in ready.stops(moving=closed))
    return lighted(stops, closed=closed)


@lru_cache(maxsize=256)
def _sampled(stops: Stops, wrap: Wrap) -> Sampler:
    return Sampler([(stop.position, stop.color) for stop in stops], wrap)


def _whole(number: float) -> int:
    """Return the next whole number, but forgive what is left of a rounding error."""
    return ceil(number - 1e-9)


def stagger(lamp: int) -> float:
    """Return a part of a time, 0-1, by which a lamp is later than others.

    However many lamps there are, they are spread over the time. So a network gets the commands of
    an effect in which every lamp has its own knots one by one, and not all at once.
    """
    return int(f"{lamp:016b}"[::-1], 2) / 2**16


# Stand in for the colours of "* Random Cycle" when that is compiled. The next wave has other ones,
# so none of them can be left out only because it is much like the others in this wave.
_UNLIKE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255), WHITE


# --- the registry ---------------------------------------------------------------------------------

# What the auroras have behind their names. The plain one will always lead to WLED's Aurora, which
# had it first (ADR 0020).
SUFFIX = " (native)"

_CONTROLS = {*Settings.__dataclass_fields__, *Motion.__dataclass_fields__}
_CHANNELS = {"color", "brightness", "temperature"}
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
    passing: bool = False,
    along: bool = True,
    once: bool = False,
    slow: int = 1,
    ramp: Callable[[Course], float] | None = None,
    follows: bool = False,
    closed: bool = True,
    grain: float | None = None,
    least: int = 1,
    most: float = inf,
) -> Callable[[EdgeT], EdgeT]:
    """Register a function as a native effect; ``NativeSpec`` explains what it has to declare.

    The name must not be one of WLED's, with or without the prefix and in any case: whoever asks for
    an effect gets one of the two.
    """
    code = f"FAUXLED_{name.removesuffix(SUFFIX).upper().replace(' ', '_')}"
    palettes = {palette.name: palette.index for palette in load_palettes()}
    if name.casefold().startswith(PREFIX.casefold()):
        raise ValueError(f"only the effects of WLED begin with {PREFIX}")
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
    if fades is None and not follows:
        raise ValueError(f"{name} has to declare how many fades a lamp makes")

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
            passing=passing,
            along=along,
            once=once,
            slow=slow,
            ramp=ramp,
            follows=follows,
            closed=closed,
            grain=grain,
            least=least,
            most=most,
        )
        return function

    return register


def registered() -> dict[str, NativeSpec]:
    """Return the native effects registered so far by code, in the order of their names."""
    return dict(sorted(_registry.items(), key=lambda item: item[1].name))
