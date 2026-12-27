"""The effect API: what a user can set, what an effect is given, and how effects are registered.

An effect is a pure function from a ``Context`` to the colour of one pixel. It does no I/O, reads no
clock and keeps nothing between calls (R1). What WLED says about an effect, such as its name, its
controls and its defaults, is read from the manifest and never repeated in code (D6).

Some effects have particles. They have a second pure function, a step, which returns the particles
that follow from others. Whoever draws the effect keeps them (ADR 0005).
"""

import math
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

from fauxled.color import BLACK, RGB, ColorTemperature, temperature_to_rgb
from fauxled.manifest import Effect, load_effects, load_palettes
from fauxled.palette import Meta, Sampler, Wrap, sampler
from fauxled.particles import STEP_MS, Particle, Particles, shining
from fauxled.rng import Random

# --- what a user can set --------------------------------------------------------------------------

SOLID = "FX_MODE_STATIC"  # the effect that a new WLED strip starts with
ORANGE = RGB(255, 160, 0)  # and its colour

# The highest value of each control that is a number; the lowest is 0.
TOPS = {
    "speed": 255,
    "intensity": 255,
    "custom1": 255,
    "custom2": 255,
    "custom3": 31,
    "palette": len(load_palettes()) - 1,
}


@dataclass(frozen=True, slots=True)
class Settings:
    """The controls of a strip, on WLED's scales and with WLED's starting values.

    Raises ``ValueError`` for a value WLED does not allow, so settings are valid once they exist.
    """

    speed: int = 128
    intensity: int = 128
    custom1: int = 128
    custom2: int = 128
    custom3: int = 16  # up to 31; the other sliders go up to 255
    check1: bool = False
    check2: bool = False
    check3: bool = False
    palette: int = 0  # a WLED palette ID
    color1: RGB | ColorTemperature = ORANGE  # a temperature for a white that was chosen by it
    color2: RGB = BLACK
    color3: RGB = BLACK

    @property
    def colors(self) -> tuple[RGB, RGB, RGB]:
        """The three colours as an effect is given them. It knows nothing of temperatures."""
        first = self.color1
        if isinstance(first, ColorTemperature):
            first = temperature_to_rgb(first).color
        return first, self.color2, self.color3

    def __post_init__(self) -> None:
        """Check every value."""
        for name, top in TOPS.items():
            if not _is_whole(getattr(self, name), top):
                raise ValueError(f"{name} must be a whole number from 0 to {top}")
        for name in ("check1", "check2", "check3"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false")
        for name in ("color1", "color2", "color3"):
            color = getattr(self, name)
            if not is_color(color) and not (name == "color1" and _is_white(color)):
                other = " or a temperature in whole kelvins" if name == "color1" else ""
                raise ValueError(f"{name} must be an RGB colour with channels from 0 to 255{other}")


def is_color(value: object) -> bool:
    """Return whether this is an RGB colour with whole channels from 0 to 255."""
    return isinstance(value, RGB) and all(_is_whole(channel, 255) for channel in value)


def _is_white(value: object) -> bool:
    return isinstance(value, ColorTemperature) and _is_whole(value.kelvin, math.inf, 1)


def _is_whole(value: object, top: float, least: int = 0) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and least <= value <= top


def plain_white(effect: str, color1: RGB | ColorTemperature) -> ColorTemperature | None:
    """Return the temperature of a look that is plain white light, or None for any other look.

    That is Solid in a white that was chosen by its temperature, and white LEDs can show it. All
    other looks are made of colours, also where these happen to be white (ADR 0010).
    """
    return color1 if effect == SOLID and isinstance(color1, ColorTemperature) else None


def to_json(setting: Any) -> Any:
    """Return a setting as plain JSON: a colour is a list, and a temperature has its unit."""
    if isinstance(setting, ColorTemperature):
        return {"kelvin": setting.kelvin}
    return list(setting) if isinstance(setting, RGB) else setting


def from_json(value: Any) -> Any:
    """Turn what ``to_json`` returned back into a setting; ``Settings`` checks the rest."""
    match value:
        case {"kelvin": kelvin}:
            return ColorTemperature(kelvin)
        case [red, green, blue]:
            return RGB(red, green, blue)
    return value


def scale(slider: int) -> float:
    """Read a 0-255 slider as a factor: 1 at 128 and doubling every 64 steps, so 1/4 to about 4."""
    return math.exp2((slider - 128) / 64)


# --- what an effect is given ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Context:
    """Everything an effect may look at to colour one pixel."""

    x: int  # the pixel, counted from 0
    length: int  # the number of pixels on the strip
    t: float  # effect time in ms; the engine has already applied both speed controls to it
    strip_t: float  # strip time in ms: like t, but without the effect speed slider
    speed: int
    intensity: int
    custom1: int
    custom2: int
    custom3: int
    check1: bool
    check2: bool
    check3: bool
    color1: RGB
    color2: RGB
    color3: RGB
    palette: Sampler
    palette_is_default: bool  # then `palette` is the one that the effect chose for "Default"
    random: Random
    before: RGB  # what the pixel showed when the effect or a setting was last changed
    since: float  # strip time in ms since that change
    particles: Particles  # those of the last step; none if the effect has no step
    lag: float  # effect time in ms since that step

    @property
    def along(self) -> float:
        """The place on the strip, from 0 at the first pixel to 1 at the last."""
        return self.x / max(self.length - 1, 1)

    def near(self, width: float = 1.0, blur: int = 0) -> Iterator[tuple[Particle, float]]:
        """Yield the particles that shine on the pixel, each with the part of its light, 0-1."""
        return shining(self.particles, self.x, self.lag, width, blur)

    def palette_or(self, color: RGB) -> RGB:
        """Return the palette, spread along the strip, or a colour while the palette is "Default".

        For a part of an effect that has another colour than the first one until the user chooses a
        palette. In many effects the background is such a part.
        """
        return color if self.palette_is_default else self.palette(self.along)


@dataclass(frozen=True, slots=True)
class Step:
    """Everything an effect may look at to let its particles go on for ``STEP_MS``."""

    number: int  # counted from the start of the effect
    length: int  # the number of pixels on the strip
    settings: Settings
    random: Random

    def due(self, every: float, *key: int) -> bool:
        """Return whether something that happens about every so many ms does so in this step.

        It happens once in each stretch of this length, at a random moment of its first half. So
        four of them never happen within a second if ``every`` is 400 or more.
        """
        stretch, into = divmod(self.number * STEP_MS, every)
        moment = self.random(*key, int(stretch)) * every / 2
        return moment <= into < moment + STEP_MS


class Memory(NamedTuple):
    """What an effect with a step remembers: how many steps it has taken, and its particles."""

    step: int
    particles: Particles


# --- the registry ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EffectSpec:
    """A registered effect: WLED's entry for it and the function that draws it."""

    meta: Effect
    function: Callable[[Context], RGB]
    default_palette: int  # the ID of the palette that "Default" stands for
    idle: frozenset[str] = frozenset()  # the controls that WLED shows but that change nothing here
    step: Callable[[Step, Particles], Iterable[Particle]] | None = None  # for one with particles

    @property
    def code(self) -> str:
        """WLED's ``FX_MODE_*`` code."""
        return self.meta.code

    @property
    def name(self) -> str:
        """The name that people see; ``meta.name`` is what WLED calls it."""
        return shown(self.meta)

    @property
    def controls(self) -> Mapping[str, str]:
        """The controls that change something, each with WLED's label."""
        return {name: label for name, label in controls(self.meta).items() if name not in self.idle}

    @property
    def presets(self) -> Mapping[str, Any]:
        """The settings that WLED presets with it."""
        return defaults(self.meta)

    def pace(self, settings: Settings) -> float:
        """Return how fast effect time runs compared with strip time."""
        return scale(settings.speed) if has_speed(self.meta, settings) else 1.0


_registry: dict[str, EffectSpec] = {}


def effect[RenderT: Callable[[Context], RGB]](
    code: str,
    *,
    default_palette: str = "* Color 1",
    idle: tuple[str, ...] = (),
    step: Callable[[Step, Particles], Iterable[Particle]] | None = None,
) -> Callable[[RenderT], RenderT]:
    """Register a function as the WLED effect with this ``FX_MODE_*`` code.

    ``default_palette`` is what WLED's palette "Default" means for the effect. WLED's documentation
    says it depends on the effect and is the primary colour for most.

    ``idle`` names the controls that WLED shows for the effect but that change nothing here, because
    nothing tells what they are for. The first colour is also idle if it only shows once the user
    has chosen a palette that is made of it.

    ``step`` returns the particles that follow from others after a step. The effect finds them in
    ``ctx.particles``. At first there are none.
    """
    meta = next((entry for entry in load_effects() if entry.code == code), None)
    palette = next((entry for entry in load_palettes() if entry.name == default_palette), None)
    if meta is None:
        raise ValueError(f"WLED has no effect {code}")
    if palette is None:
        raise ValueError(f"WLED has no palette {default_palette!r}")
    if code in _registry:
        raise ValueError(f"{code} is already registered")
    for name in idle:
        if name not in controls(meta):
            raise ValueError(f"{meta.name} has no control {name!r}")

    def register(function: RenderT) -> RenderT:
        _registry[code] = EffectSpec(meta, function, palette.index, frozenset(idle), step)
        return function

    return register


def registered() -> dict[str, EffectSpec]:
    """Return the effects registered so far by code, in WLED's order."""
    return dict(sorted(_registry.items(), key=lambda item: item[1].meta.index))


WARM_UP = 400  # steps before a frame that is drawn on its own: 10 seconds of effect time
CATCH_UP = 4000  # the longest gap that is made up for, 100 seconds: 5 at the highest speeds


def recall(
    spec: EffectSpec,
    settings: Settings,
    *,
    length: int,
    t: float,
    seed: int,
    memory: Memory | None = None,
) -> Memory | None:
    """Return what an effect remembers at a time: an earlier memory of it, taken on step by step.

    The steps lie at fixed moments of effect time, so it does not matter how often one asks. Without
    a memory, or with one from too long ago, the effect has had 10 seconds to begin.
    """
    if spec.step is None:
        return None
    now = int(t // STEP_MS)
    if memory is None or not now - CATCH_UP <= memory.step <= now:
        memory = Memory(max(now - WARM_UP, 0), ())
    random, particles = Random(seed), memory.particles
    for number in range(memory.step + 1, now + 1):
        particles = tuple(spec.step(Step(number, length, settings, random), particles))
    return Memory(now, particles)


def render(
    spec: EffectSpec,
    settings: Settings,
    *,
    length: int,
    t: float,
    strip_t: float,
    seed: int,
    wrap: Wrap = Wrap.IF_MOVING,
    before: Sequence[RGB] | None = None,
    since: float | None = None,
    memory: Memory | None = None,
) -> tuple[RGB, ...]:
    """Draw one frame: the colour of every pixel at one moment.

    ``before`` is the frame that the strip showed when its look was last changed, and ``since`` is
    the strip time since then. Without them, the strip has come up from dark (ADR 0004).

    ``memory`` is what ``recall`` has returned for this moment or an earlier one. It saves the steps
    since the effect began, and tells an effect with particles where they really are (ADR 0005).

    A native core would replace this function and ``recall``, and nothing else. They are given plain
    values, return plain values, and keep nothing between two calls (ADR 0001).
    """
    colors = settings.colors
    is_default = settings.palette == Meta.DEFAULT
    number = spec.default_palette if is_default else settings.palette
    # The palette draws from its own numbers, so a random palette is unrelated to a random effect.
    palette = sampler(number, colors, Random(~seed), strip_t, wrap)
    random = Random(seed)
    chosen = (
        settings.speed,
        settings.intensity,
        settings.custom1,
        settings.custom2,
        settings.custom3,
        settings.check1,
        settings.check2,
        settings.check3,
    )
    frame = before or (BLACK,) * length
    passed = strip_t if since is None else since
    same = length, t, strip_t, *chosen, *colors, palette, is_default, random
    now = recall(spec, settings, length=length, t=t, seed=seed, memory=memory)
    particles = now.particles if now else ()
    rest = passed, particles, t % STEP_MS
    return tuple(spec.function(Context(x, *same, frame[x], *rest)) for x in range(length))


# --- WLED's metadata ------------------------------------------------------------------------------

# WLED's keys for the settings an effect can preset. The other keys that occur do not matter here:
# how a matrix shows the effect (m12), which sound to simulate (si), and the mirroring that one 2-D
# effect turns off (rev, mi, rY, mY). See tools/PARSE_NOTES.md.
_KEYS = {
    "sx": "speed",
    "ix": "intensity",
    "c1": "custom1",
    "c2": "custom2",
    "c3": "custom3",
    "o1": "check1",
    "o2": "check2",
    "o3": "check3",
    "pal": "palette",
}
# WLED's own labels, which it shows where the metadata says "!".
_SLIDERS = (
    ("speed", "Effect speed"),
    ("intensity", "Effect intensity"),
    ("custom1", "Custom 1"),
    ("custom2", "Custom 2"),
    ("custom3", "Custom 3"),
    ("check1", "Option 1"),
    ("check2", "Option 2"),
    ("check3", "Option 3"),
)
_COLORS = (("color1", "Fx"), ("color2", "Bg"), ("color3", "Cs"))


def defaults(entry: Effect) -> dict[str, Any]:
    """Return the settings that WLED presets with an effect. It leaves all others as they are."""
    presets: dict[str, Any] = {}
    for part in (entry.defaults_raw or "").split(","):
        key, _, value = part.partition("=")
        if name := _KEYS.get(key):
            presets[name] = value != "0" if name.startswith("check") else int(value)
    return presets


def controls(entry: Effect) -> dict[str, str]:
    """Return the controls WLED shows for an effect: the name of each setting and WLED's label."""
    if entry.code == SOLID:
        return {"color1": "Fx"}  # Solid has no metadata, but WLED shows only its colour
    sliders = ("!", "!") if entry.params_raw is None else entry.params_raw
    colors = ("!", "!", "!") if entry.colors_raw is None else entry.colors_raw
    palette = "!" if entry.palette_raw is None else entry.palette_raw
    shown = [
        *zip(_SLIDERS, sliders, strict=False),
        *zip(_COLORS, colors, strict=False),
        (("palette", "Color palette"), palette),
    ]
    return {name: usual if label == "!" else label for (name, usual), label in shown if label}


# What stands before the names of WLED's effects here. It is short for "legacy", which means the way
# they reach the lights: frame by frame, as only fast lights can follow. The effects themselves are
# WLED's, and exact (ADR 0020).
PREFIX = "L-"


def shown(entry: Effect) -> str:
    """Return the name under which people see one of WLED's effects: WLED's, after the prefix.

    Solid goes without. It is plain light, which any lights can show.
    """
    return entry.name if entry.code == SOLID else PREFIX + entry.name


def listed(effects: Iterable[Effect]) -> list[Effect]:
    """Return effects in the order in which people see them: Solid first, the others by name.

    Solid is plain light, which people look for more often than for any effect. The manifest and the
    registry keep WLED's own order.
    """
    return sorted(effects, key=lambda entry: (entry.code != SOLID, entry.name))


def has_speed(entry: Effect, settings: Settings) -> bool:
    """Return whether the effect's first slider is a speed.

    That is "Effect speed" for most, "Repeat speed" for Dissolve and "Frequency" for Blink Rainbow.
    Some effects use the slider for something else, such as the "Phase" of Plasma, or hide it. The
    "Shift" of Palette is a speed as long as its option "Animate Shift" is on. The "Spread" of Spots
    Fade is one with a wrong label, says WLED's pull request 5341. The "Gravity" of Bouncing Balls
    and Drip is one too, because everything that moves in them falls. The "Speed(+/-)" of PS Spray
    1D is none: it has two directions, and stands still in the middle.
    """
    shown = controls(entry)
    label = shown.get("speed", "")
    if shown.get("check1") == f"Animate {label}":
        return settings.check1
    if entry.code in ("FX_MODE_SPOTS_FADE", "FX_MODE_BOUNCINGBALLS", "FX_MODE_DRIP"):
        return True
    return ("speed" in label.lower() and "+/-" not in label) or label == "Frequency"
