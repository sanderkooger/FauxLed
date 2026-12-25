"""The effect API: what a user can set, what an effect is given, and how effects are registered.

An effect is a pure function from a ``Context`` to the colour of one pixel. It does no I/O, reads no
clock and keeps nothing between calls (R1). What WLED says about an effect, such as its name, its
controls and its defaults, is read from the manifest and never repeated in code (D6).
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from fauxled.color import BLACK, RGB
from fauxled.manifest import Effect, load_effects, load_palettes
from fauxled.palette import Meta, Sampler, Wrap, sampler
from fauxled.rng import Random

# --- what a user can set --------------------------------------------------------------------------

ORANGE = RGB(255, 160, 0)  # the colour a new WLED strip starts with

_TOPS = {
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
    color1: RGB = ORANGE
    color2: RGB = BLACK
    color3: RGB = BLACK

    def __post_init__(self) -> None:
        """Check every value."""
        for name, top in _TOPS.items():
            if not _is_whole(getattr(self, name), top):
                raise ValueError(f"{name} must be a whole number from 0 to {top}")
        for name in ("check1", "check2", "check3"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false")
        for name in ("color1", "color2", "color3"):
            if not is_color(getattr(self, name)):
                raise ValueError(f"{name} must be an RGB colour with channels from 0 to 255")


def is_color(value: object) -> bool:
    """Return whether this is an RGB colour with whole channels from 0 to 255."""
    return isinstance(value, RGB) and all(_is_whole(channel, 255) for channel in value)


def _is_whole(value: object, top: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= top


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

    @property
    def along(self) -> float:
        """The place on the strip, from 0 at the first pixel to 1 at the last."""
        return self.x / max(self.length - 1, 1)

    def palette_or(self, color: RGB) -> RGB:
        """Return the palette, spread along the strip, or a colour while the palette is "Default".

        For a part of an effect that has another colour than the first one until the user chooses a
        palette. In many effects the background is such a part.
        """
        return color if self.palette_is_default else self.palette(self.along)


# --- the registry ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EffectSpec:
    """A registered effect: WLED's entry for it and the function that draws it."""

    meta: Effect
    function: Callable[[Context], RGB]
    default_palette: int  # the ID of the palette that "Default" stands for
    idle: frozenset[str] = frozenset()  # the controls that WLED shows but that change nothing here

    def pace(self, settings: Settings) -> float:
        """Return how fast effect time runs compared with strip time."""
        return scale(settings.speed) if has_speed(self.meta, settings) else 1.0


_registry: dict[str, EffectSpec] = {}


def effect[RenderT: Callable[[Context], RGB]](
    code: str, *, default_palette: str = "* Color 1", idle: tuple[str, ...] = ()
) -> Callable[[RenderT], RenderT]:
    """Register a function as the WLED effect with this ``FX_MODE_*`` code.

    ``default_palette`` is what WLED's palette "Default" means for the effect. WLED's documentation
    says it depends on the effect and is the primary colour for most.

    ``idle`` names the controls that WLED shows for the effect but that change nothing here, because
    nothing tells what they are for. The first colour is also idle if it only shows once the user
    has chosen a palette that is made of it.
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
        _registry[code] = EffectSpec(meta, function, palette.index, frozenset(idle))
        return function

    return register


def registered() -> dict[str, EffectSpec]:
    """Return the effects registered so far by code, in WLED's order."""
    return dict(sorted(_registry.items(), key=lambda item: item[1].meta.index))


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
) -> tuple[RGB, ...]:
    """Draw one frame: the colour of every pixel at one moment.

    ``before`` is the frame that the strip showed when its look was last changed, and ``since`` is
    the strip time since then. Without them, the strip has come up from dark (ADR 0004).

    A native core would replace this function and nothing else. It is given plain values, the
    colours are all it returns, and it keeps nothing between two calls (ADR 0001).
    """
    colors = settings.color1, settings.color2, settings.color3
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
    return tuple(spec.function(Context(x, *same, frame[x], passed)) for x in range(length))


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
    if entry.code == "FX_MODE_STATIC":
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


def has_speed(entry: Effect, settings: Settings) -> bool:
    """Return whether the effect's first slider is a speed.

    That is "Effect speed" for most, "Repeat speed" for Dissolve and "Frequency" for Blink Rainbow.
    Some effects use the slider for something else, such as the "Phase" of Plasma, or hide it. The
    "Shift" of Palette is a speed as long as its option "Animate Shift" is on. The "Spread" of Spots
    Fade is one with a wrong label, says WLED's pull request 5341. The "Gravity" of Bouncing Balls
    and Drip is one too, because everything that moves in them falls.
    """
    shown = controls(entry)
    label = shown.get("speed", "")
    if shown.get("check1") == f"Animate {label}":
        return settings.check1
    if entry.code in ("FX_MODE_SPOTS_FADE", "FX_MODE_BOUNCINGBALLS", "FX_MODE_DRIP"):
        return True
    return "speed" in label.lower() or label == "Frequency"
