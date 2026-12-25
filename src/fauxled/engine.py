"""The strip: turns elapsed time into a colour for every fixture.

A ``Strip`` does no I/O and starts no tasks; whoever owns it asks for a frame and sends it. It is
not thread-safe: use it from one thread at a time.
"""

import sys
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, fields, replace
from typing import Any, Literal

from fauxled.color import BLACK, RGB, ColorTemperature, crossfade, temperature_to_rgb
from fauxled.effect import (
    SOLID,
    EffectSpec,
    Memory,
    Settings,
    defaults,
    from_json,
    is_color,
    plain_white,
    recall,
    render,
    to_json,
)
from fauxled.effects import EFFECTS, find
from fauxled.palette import Wrap
from fauxled.particles import Particle
from fauxled.playlist import Playlist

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
    white: ColorTemperature | None = None  # what all of them show, if it is plain white light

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
        white_apart: bool = False,
        tolerance: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Start with WLED's defaults: the effect Solid in orange.

        ``crossfade_ms`` is how long a visible change takes; the default is WLED's, and 0 makes it a
        cut. It is an attribute too, and a new value counts from the next change. So is
        ``white_apart``, for lights that have one mode for colours and another for plain white. They
        cannot fade from the one to the other, so such a change is always a cut (S4). ``tolerance``
        is the largest difference per colour channel that is not worth sending.
        """
        self.fixtures = tuple(fixtures)
        if not self.fixtures or len(set(self.fixtures)) < len(self.fixtures):
            raise ValueError("a strip needs at least one fixture, and each fixture only once")
        self._seed = seed
        self._wrap = wrap
        self.crossfade_ms = crossfade_ms
        self.white_apart = white_apart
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
        # The playlist, the number of the entry that is on, and how long it has been on.
        self._playlist: Playlist | None = None
        self._entry = 0
        self._entry_ms = 0.0

        self._last_tick: float | None = None
        self._fade_left_ms = 0.0
        self._shown: tuple[RGB, ...] | None = None
        self._mired: float | None = None  # what is shown, as long as it is plain white light
        self._sent: dict[str, RGB] = {}
        self._sent_white: ColorTemperature | None = None  # the temperature of the last frame

    # --- what it shows ----------------------------------------------------------------------------

    @property
    def effect(self) -> str:
        """The ``FX_MODE_*`` code of the active effect."""
        return self._spec.meta.code

    def select(self, code: str) -> None:
        """Start an effect from its beginning.

        The settings WLED presets with the effect are applied; all others stay as they are. A
        playlist ends, because this is what the user wants to see now.
        """
        spec = find(code)
        self._playlist = None
        self._change(spec, replace(self._settings, **defaults(spec.meta)), afresh=True)

    def restart(self) -> None:
        """Start the active effect from its beginning again, with its settings; a playlist ends."""
        self._playlist = None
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

    def _change(
        self,
        spec: EffectSpec,
        settings: Settings,
        *,
        afresh: bool = False,
        fade_ms: float | None = None,
    ) -> None:
        """Take over a new look, and fade over to it if it differs from the old one right now."""
        old = self._draw()
        if self._shown or self._strip_ms:  # else the strip is new, and all its lights are dark
            self._before = self._shown or old
        self._changed_ms = self._strip_ms
        self._spec, self._settings = spec, settings
        if afresh:
            self._effect_ms, self._memory = 0.0, Memory(0, ()) if spec.step else None
        if self._draw() != old:
            self._fade_left_ms = self.crossfade_ms if fade_ms is None else fade_ms

    # --- playlists (ADR 0007) ---------------------------------------------------------------------

    @property
    def playlist(self) -> Playlist | None:
        """The playlist that is being played."""
        return self._playlist

    def play(self, playlist: Playlist | None) -> None:
        """Show the entries of a playlist one after another, from the beginning of the first.

        Settings that are changed in the meantime hold until the next entry. After the last round,
        the strip stays on the last entry. None ends a playlist and leaves its look as it is.
        """
        self._playlist = playlist
        if playlist is not None:
            self._turn_to(playlist, 0, self.crossfade_ms, afresh=True)

    def skip(self, step: Literal[1, -1]) -> None:
        """Go to the next entry of the playlist, or back to the one before.

        Before the first entry comes the last one of the list, and after the very last entry the
        playlist is over.
        """
        playlist = self._playlist
        if playlist is None:
            raise ValueError("there is no playlist")
        if self._entry == playlist.last and step == 1:
            self._playlist = None
        else:
            number = self._entry + step
            number = number if number >= 0 else len(playlist.entries) - 1
            self._turn_to(playlist, number, self.crossfade_ms)

    def _turn_to(
        self, playlist: Playlist, number: int, fade_ms: float, *, afresh: bool = False
    ) -> None:
        """Show an entry. If its effect is on already, it goes on unless ``afresh`` is set."""
        self._entry, self._entry_ms = number, 0.0
        entry = playlist.entry(number)
        spec = find(entry.effect)
        afresh = afresh or spec is not self._spec
        self._change(spec, entry.settings, afresh=afresh, fade_ms=min(fade_ms, entry.ms))

    def _play_on(self, playlist: Playlist, elapsed_ms: float) -> float:
        """Let a playlist go on; return for how much of this time the present look has been on.

        An entry begins at its own moment, which is hardly ever that of a frame.
        """
        number, ms = playlist.place(self._entry, self._entry_ms + elapsed_ms)
        if number != self._entry:
            self._pass(elapsed_ms - ms)
            self._turn_to(playlist, number, playlist.crossfade_ms)
            elapsed_ms = ms
        self._entry_ms = ms
        if number == playlist.last and ms >= playlist.entry(number).ms:
            self._playlist = None
        return elapsed_ms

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
        if self._playlist is not None:
            elapsed_ms = self._play_on(self._playlist, elapsed_ms)
        self._pass(elapsed_ms)

        colors, white = self._draw(), plain_white(self.effect, self._settings.color1)
        cut = self.white_apart and (white is None) != (self._mired is None)
        if self._shown is None or cut or elapsed_ms >= self._fade_left_ms:
            self._fade_left_ms = 0.0
            self._mired = white and white.mired
        else:
            # The effect moves on during a crossfade, so each frame goes from what is shown now
            # towards what the effect wants now, for the part of the remaining time that passed.
            part = elapsed_ms / self._fade_left_ms
            self._fade_left_ms -= elapsed_ms
            if white is None or self._mired is None:
                # Colours all the way, also to plain white light. For a light that has only whites,
                # they are whites too, and in the end it is told the very temperature.
                pairs = zip(self._shown, colors, strict=True)
                colors = tuple(crossfade(shown, wanted, part) for shown, wanted in pairs)
                white = self._mired = None
            else:
                # From white to white. Lights count in whole mireds, so each frame has a whole one,
                # and what is left over counts for the next frame.
                self._mired += (white.mired - self._mired) * part
                white = ColorTemperature.from_mired(max(round(self._mired), 1))
                colors = (temperature_to_rgb(white).color,) * len(colors)
        self._shown = colors
        if white != self._sent_white:
            # Every light has to be told, even if its colour is still the same.
            self._sent_white = white
            self._sent.clear()
        return Frame(tuple(map(self._target, self.fixtures, colors)), white)

    def _pass(self, elapsed_ms: float) -> None:
        """Let time pass for the effect and its particles."""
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
        names = (field.name for field in fields(Settings))
        memory, playlist = self._memory, self._playlist
        return {
            "effect": self.effect,
            **{name: to_json(getattr(self._settings, name)) for name in names},
            "master_speed": self._master_speed,
            "seed": self._seed,
            "effect_ms": self._effect_ms,
            "strip_ms": self._strip_ms,
            "before": [list(color) for color in self._before],
            "changed_ms": self._changed_ms,
            "memory": memory and [memory.step, [list(particle) for particle in memory.particles]],
            "playlist": playlist
            and {**playlist.saved, "entry": self._entry, "entry_ms": self._entry_ms},
        }

    def restore(self, state: Mapping[str, Any]) -> None:
        """Go on from a saved state, and send every fixture its target again.

        What the state does not mention gets its default. Raises ``ValueError`` and changes nothing
        if a value is not valid.
        """
        spec = find(state.get("effect", SOLID))
        names = [field.name for field in fields(Settings) if field.name in state]
        settings = Settings(**{name: from_json(state[name]) for name in names})
        master_speed = _number("master_speed", state.get("master_speed", 1.0), MIN_SPEED, MAX_SPEED)
        effect_ms = _number("effect_ms", state.get("effect_ms", 0.0), 0)
        strip_ms = _number("strip_ms", state.get("strip_ms", 0.0), 0)
        before = _frame("before", state.get("before", []), len(self.fixtures))
        changed_ms = _number("changed_ms", state.get("changed_ms", 0.0), 0, strip_ms)
        memory = _memory("memory", state.get("memory"))
        playlist, entry, entry_ms = _playlist("playlist", state.get("playlist"))
        seed = state.get("seed", 0)
        if not isinstance(seed, int):
            raise ValueError("seed must be a whole number")

        self._spec, self._settings, self._master_speed = spec, settings, master_speed
        self._effect_ms, self._strip_ms, self._seed = effect_ms, strip_ms, seed
        self._before, self._changed_ms, self._memory = before, changed_ms, memory
        self._playlist, self._entry, self._entry_ms = playlist, entry, entry_ms
        self._fade_left_ms = self.crossfade_ms
        self._sent.clear()


def _number(name: str, value: object, low: float, high: float = MAX_FLOAT) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
        limits = f"at least {low}" if high == MAX_FLOAT else f"from {low} to {high}"
        raise ValueError(f"{name} must be a number, {limits}")
    return value


def _frame(name: str, value: object, length: int) -> tuple[RGB, ...]:
    """Return a saved frame, cut or filled up with dark lights to fit a strip of this length."""
    colors = tuple(map(from_json, value)) if isinstance(value, list | tuple) else ()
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


def _playlist(name: str, value: Any) -> tuple[Playlist | None, int, float]:
    """Return a saved playlist, the number of the entry that was on, and how long it had been on."""
    if value is None:
        return None, 0, 0.0
    playlist = Playlist.load(value)
    number, ms = value.get("entry", 0), value.get("entry_ms", 0.0)
    last = MAX_FLOAT if playlist.last is None else playlist.last
    if not isinstance(number, int):
        raise ValueError(f"the entry of a {name} must be a whole number")
    return playlist, int(_number("entry", number, 0, last)), _number("entry_ms", ms, 0)
