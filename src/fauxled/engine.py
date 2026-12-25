"""The strip: turns elapsed time into a colour for every fixture.

A ``Strip`` does no I/O and starts no tasks; whoever owns it asks for a frame and sends it. It is
not thread-safe: use it from one thread at a time.
"""

import sys
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, fields, replace
from typing import Any

from fauxled.color import BLACK, RGB, crossfade
from fauxled.effect import EffectSpec, Memory, Settings, defaults, is_color, recall, render
from fauxled.effects import EFFECTS
from fauxled.palette import Wrap
from fauxled.particles import Particle

SOLID = "FX_MODE_STATIC"  # the effect a strip starts with, as in WLED
MIN_SPEED, MAX_SPEED = 0.1, 5.0  # the limits of the master speed (P2a)
MAX_FLOAT = sys.float_info.max  # leaves out infinity
MAX_PARTICLE = 1e12  # the most for each of the numbers that a particle is made of


@dataclass(frozen=True, slots=True)
class Target:
    """The colour one fixture has to show."""

    fixture: str
    color: RGB
    changed: bool  # false if the fixture was already sent this colour, or one very close to it


@dataclass(frozen=True, slots=True)
class Frame:
    """The targets of all fixtures at one moment, in the order of the strip."""

    targets: tuple[Target, ...]

    @property
    def colors(self) -> tuple[RGB, ...]:
        """The colours of the whole strip."""
        return tuple(target.color for target in self.targets)

    @property
    def changed(self) -> tuple[Target, ...]:
        """The targets that have to be sent (S7)."""
        return tuple(target for target in self.targets if target.changed)


class Strip:
    """An ordered group of fixtures that behaves as one WLED strip, one pixel each (R2)."""

    def __init__(
        self,
        fixtures: Iterable[str],
        *,
        seed: int = 0,
        wrap: Wrap = Wrap.IF_MOVING,
        crossfade_ms: float = 750,
        tolerance: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Start with WLED's defaults: the effect Solid in orange.

        ``crossfade_ms`` is how long a visible change takes; the default is WLED's, and 0 makes it a
        cut. It is an attribute too, and a new value counts from the next change. ``tolerance`` is
        the largest difference per colour channel that is not worth sending.
        """
        self.fixtures = tuple(fixtures)
        if not self.fixtures or len(set(self.fixtures)) < len(self.fixtures):
            raise ValueError("a strip needs at least one fixture, and each fixture only once")
        self._seed = seed
        self._wrap = wrap
        self.crossfade_ms = crossfade_ms
        self._tolerance = tolerance
        self._clock = clock

        self._spec = EFFECTS[SOLID]
        self._settings = Settings()
        self._master_speed = 1.0
        # Time is added up tick by tick, already scaled, so a change of speed never makes it jump.
        self._effect_ms = 0.0
        self._strip_ms = 0.0
        # What is kept of the past: the frame shown when the look was last changed (ADR 0004), and
        # the particles of an effect that has some (ADR 0005).
        self._before = (BLACK,) * len(self.fixtures)
        self._changed_ms = 0.0  # the strip time of that moment
        self._memory: Memory | None = None

        self._last_tick: float | None = None
        self._fade_left_ms = 0.0
        self._shown: tuple[RGB, ...] | None = None
        self._sent: dict[str, RGB] = {}

    # --- what it shows ----------------------------------------------------------------------------

    @property
    def effect(self) -> str:
        """The ``FX_MODE_*`` code of the active effect."""
        return self._spec.meta.code

    def select(self, code: str) -> None:
        """Start an effect from its beginning.

        The settings WLED presets with the effect are applied; all others stay as they are.
        """
        spec = _find(code)
        self._change(spec, replace(self._settings, **defaults(spec.meta)), afresh=True)

    def restart(self) -> None:
        """Start the active effect from its beginning again, with its settings as they are."""
        self._change(self._spec, self._settings, afresh=True)

    @property
    def settings(self) -> Settings:
        """The controls of the active effect; assign a changed copy to change them."""
        return self._settings

    @settings.setter
    def settings(self, settings: Settings) -> None:
        if settings != self._settings:
            self._change(self._spec, settings)

    @property
    def master_speed(self) -> float:
        """How fast time runs for the whole strip, from 0.1 to 5 times (P2a)."""
        return self._master_speed

    @master_speed.setter
    def master_speed(self, speed: float) -> None:
        self._master_speed = _number("master_speed", speed, MIN_SPEED, MAX_SPEED)

    def _change(self, spec: EffectSpec, settings: Settings, *, afresh: bool = False) -> None:
        """Take over a new look, and fade over to it if it differs from the old one right now."""
        old = self._draw()
        if self._shown or self._strip_ms:  # else the strip is new, and all its lights are dark
            self._before = self._shown or old
        self._changed_ms = self._strip_ms
        self._spec, self._settings = spec, settings
        if afresh:
            self._effect_ms, self._memory = 0.0, Memory(0, ()) if spec.step else None
        if self._draw() != old:
            self._fade_left_ms = self.crossfade_ms

    # --- frames -----------------------------------------------------------------------------------

    def tick(self) -> Frame:
        """Return the frame for the present moment, as told by the clock."""
        now = self._clock()
        elapsed = 0.0 if self._last_tick is None else now - self._last_tick
        self._last_tick = now
        return self.advance(elapsed * 1000)

    def advance(self, elapsed_ms: float) -> Frame:
        """Let time pass and return the frame that follows."""
        _number("elapsed_ms", elapsed_ms, 0)
        passed = elapsed_ms * self._master_speed
        self._strip_ms += passed
        self._effect_ms += passed * self._spec.pace(self._settings)
        self._memory = recall(
            self._spec,
            self._settings,
            length=len(self.fixtures),
            t=self._effect_ms,
            seed=self._seed,
            memory=self._memory,
        )

        colors = self._draw()
        if self._shown is None or elapsed_ms >= self._fade_left_ms:
            self._fade_left_ms = 0.0
        else:
            # The effect moves on during a crossfade, so each frame goes from what is shown now
            # towards what the effect wants now, for the part of the remaining time that passed.
            part = elapsed_ms / self._fade_left_ms
            pairs = zip(self._shown, colors, strict=True)
            colors = tuple(crossfade(shown, wanted, part) for shown, wanted in pairs)
            self._fade_left_ms -= elapsed_ms
        self._shown = colors
        return Frame(tuple(map(self._target, self.fixtures, colors)))

    def _draw(self) -> tuple[RGB, ...]:
        return render(
            self._spec,
            self._settings,
            length=len(self.fixtures),
            t=self._effect_ms,
            strip_t=self._strip_ms,
            seed=self._seed,
            wrap=self._wrap,
            before=self._before,
            since=self._strip_ms - self._changed_ms,
            memory=self._memory,
        )

    def _target(self, fixture: str, color: RGB) -> Target:
        sent = self._sent.get(fixture)
        # Comparing with what was sent, not with the last frame, lets small steps add up.
        changed = sent != color and (
            sent is None
            or color == BLACK  # the difference between off and almost off is easy to see
            or max(abs(a - b) for a, b in zip(sent, color, strict=True)) > self._tolerance
        )
        if changed:
            self._sent[fixture] = color
        return Target(fixture, color, changed)

    def resend(self, fixture: str) -> None:
        """Send this fixture its next target in any case.

        For a target that was dropped or failed (S6), and for a fixture that comes back (S8).
        """
        if fixture not in self.fixtures:
            raise ValueError(f"{fixture} is not a fixture of this strip")
        self._sent.pop(fixture, None)

    # --- saved state ------------------------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """Return everything that is needed to go on from here, as plain JSON values (S9, H5)."""
        settings = {field.name: getattr(self._settings, field.name) for field in fields(Settings)}
        memory = self._memory
        return {
            "effect": self.effect,
            **{name: list(v) if isinstance(v, RGB) else v for name, v in settings.items()},
            "master_speed": self._master_speed,
            "seed": self._seed,
            "effect_ms": self._effect_ms,
            "strip_ms": self._strip_ms,
            "before": [list(color) for color in self._before],
            "changed_ms": self._changed_ms,
            "memory": memory and [memory.step, [list(particle) for particle in memory.particles]],
        }

    def restore(self, state: Mapping[str, Any]) -> None:
        """Go on from a saved state, and send every fixture its target again.

        What the state does not mention gets its default. Raises ``ValueError`` and changes nothing
        if a value is not valid.
        """
        spec = _find(state.get("effect", SOLID))
        names = [field.name for field in fields(Settings) if field.name in state]
        settings = Settings(**{name: _setting(state[name]) for name in names})
        master_speed = _number("master_speed", state.get("master_speed", 1.0), MIN_SPEED, MAX_SPEED)
        effect_ms = _number("effect_ms", state.get("effect_ms", 0.0), 0)
        strip_ms = _number("strip_ms", state.get("strip_ms", 0.0), 0)
        before = _frame("before", state.get("before", []), len(self.fixtures))
        changed_ms = _number("changed_ms", state.get("changed_ms", 0.0), 0, strip_ms)
        memory = _memory("memory", state.get("memory"))
        seed = state.get("seed", 0)
        if not isinstance(seed, int):
            raise ValueError("seed must be a whole number")

        self._spec, self._settings, self._master_speed = spec, settings, master_speed
        self._effect_ms, self._strip_ms, self._seed = effect_ms, strip_ms, seed
        self._before, self._changed_ms, self._memory = before, changed_ms, memory
        self._fade_left_ms = self.crossfade_ms
        self._sent.clear()


def _find(code: object) -> EffectSpec:
    if not isinstance(code, str) or code not in EFFECTS:
        raise ValueError(f"effect {code} is not implemented")
    return EFFECTS[code]


def _number(name: str, value: object, low: float, high: float = MAX_FLOAT) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
        limits = f"at least {low}" if high == MAX_FLOAT else f"from {low} to {high}"
        raise ValueError(f"{name} must be a number, {limits}")
    return value


def _frame(name: str, value: object, length: int) -> tuple[RGB, ...]:
    """Return a saved frame, cut or filled up with dark lights to fit a strip of this length."""
    colors = tuple(map(_setting, value)) if isinstance(value, list | tuple) else ()
    if not isinstance(value, list | tuple) or not all(map(is_color, colors)):
        raise ValueError(f"{name} must be a list of RGB colours with channels from 0 to 255")
    return (*colors, *(BLACK,) * length)[:length]


def _memory(name: str, value: object) -> Memory | None:
    """Return the saved memory of an effect that has particles."""
    match value:
        case None:
            return None
        case [int(step), [*particles]] if step >= 0:
            return Memory(step, tuple(_particle(name, particle) for particle in particles))
    raise ValueError(f"{name} must be the number of a step and a list of particles")


def _particle(name: str, value: object) -> Particle:
    match value:
        case [x, v, tail, age, hue, int(kind)]:
            limits = -MAX_PARTICLE, MAX_PARTICLE
            place, speed, end, old, color = (
                _number(name, n, *limits) for n in (x, v, tail, age, hue)
            )
            return place, speed, end, old, color, int(_number(name, kind, *limits))
    raise ValueError(f"{name} must have six numbers for every particle, the last a whole one")


def _setting(value: Any) -> Any:
    """Turn a list of three channels back into a colour; ``Settings`` checks the rest."""
    return RGB(*value) if isinstance(value, list | tuple) and len(value) == 3 else value
