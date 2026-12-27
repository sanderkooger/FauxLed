"""The strip: turns elapsed time into a colour for every fixture.

A ``Strip`` does no I/O and starts no tasks; whoever owns it asks for a frame and sends it. It is
not thread-safe: use it from one thread at a time.

An effect of WLED is made of frames, for which there is ``advance``. A native one is made of fades:
for them, ``let_pass`` and ``plan`` are asked each time when a light needs something. ``advance``
works for these too, and shows what lights would do that are always in time.
"""

import sys
import time
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from math import inf
from statistics import mean
from typing import Any, Literal

from fauxled.catalogue import Spec, find
from fauxled.color import BLACK, RGB, ColorTemperature, crossfade, temperature_to_rgb
from fauxled.effect import (
    SOLID,
    EffectSpec,
    Memory,
    Settings,
    from_json,
    is_color,
    plain_white,
    recall,
    render,
    to_json,
)
from fauxled.native import USUAL_WHITES, Course, Motion, NativeSpec, shortest_fade
from fauxled.palette import Wrap
from fauxled.particles import Particle
from fauxled.planner import Fade, Lamp, Planner
from fauxled.playlist import Playlist

MIN_SPEED, MAX_SPEED = 0.1, 5.0  # the limits of the master speed (P2a)
MAX_FLOAT = sys.float_info.max  # leaves out infinity
MAX_PARTICLE = 1e12  # the most for each of the numbers that a particle is made of
_SHORTEST = 0.1, 3600  # what can be true of the shortest fade, in seconds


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


@dataclass(frozen=True, slots=True)
class Plan:
    """What a native effect needs at one moment."""

    fades: tuple[Fade | None, ...]  # for each fixture, in the order of the strip
    wake: float  # after so many seconds, a light needs something else; an answer can be sooner
    course: Course  # what is being played, and how fast that really is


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
        whites: tuple[int, int] | None = USUAL_WHITES,
        tolerance: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Start with WLED's defaults: the effect Solid in orange.

        ``crossfade_ms`` is how long a visible change takes; the default is WLED's, and 0 makes it a
        cut. It is an attribute too, and a new value counts from the next change. So is
        ``white_apart``, for lights that have one mode for colours and another for plain white. They
        cannot fade from the one to the other, so such a change is always a cut (S4). ``whites`` are
        the warmest and the coolest white that all lights have, in kelvins, or None if the white of
        some of them cannot be adjusted. ``tolerance`` is the largest difference per colour channel
        that is not worth sending.
        """
        self.fixtures = tuple(fixtures)
        if not self.fixtures or len(set(self.fixtures)) < len(self.fixtures):
            raise ValueError("a strip needs at least one fixture, and each fixture only once")
        self._seed = seed
        self._wrap = wrap
        self.crossfade_ms = crossfade_ms
        self.white_apart = white_apart
        self._whites = whites
        self._tolerance = tolerance
        self._clock = clock

        self._spec: Spec = find(SOLID)
        self._settings = Settings()
        self._motion = Motion()
        self._planner: Planner | None = None  # for a native effect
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
        """The code of the active effect; those of WLED begin with ``FX_MODE_``."""
        return self._spec.code

    @property
    def native(self) -> bool:
        """Whether the active effect is made of fades, so that ``plan`` can be asked for them."""
        return self._planner is not None

    def select(self, effect: str) -> None:
        """Start an effect, given by its code or a name, from its beginning.

        The settings WLED presets with the effect are applied; all others stay as they are. A
        playlist ends, because this is what the user wants to see now.
        """
        spec = self.check(effect)
        self._playlist = None
        self._change(spec, replace(self._settings, **spec.presets), self._motion, afresh=True)

    def check(self, effect: str) -> Spec:
        """Return the effect with a code or a name.

        Raises ``ValueError`` if there is none, and ``UnfitError`` if these lights cannot show it.
        """
        spec = find(effect)
        if isinstance(spec, NativeSpec):
            spec.check(len(self.fixtures), self._whites)
        return spec

    def _check_all(self, playlist: Playlist | None) -> None:
        for entry in playlist.entries if playlist else ():
            self.check(entry.effect)

    def restart(self) -> None:
        """Start the active effect from its beginning again, with its settings; a playlist ends."""
        self._playlist = None
        self._change(self._spec, self._settings, self._motion, afresh=True)

    @property
    def settings(self) -> Settings:
        """The controls of the active effect; assign a changed copy to change them."""
        return self._settings

    @settings.setter
    def settings(self, settings: Settings) -> None:
        if settings != self._settings:
            self._change(self._spec, settings, self._motion)

    @property
    def motion(self) -> Motion:
        """How native effects move; assign a changed copy to change it. Others do not notice."""
        return self._motion

    @motion.setter
    def motion(self, motion: Motion) -> None:
        if motion == self._motion:
            return
        if self._planner is None:
            self._motion = motion
        else:
            self._change(self._spec, self._settings, motion)

    @property
    def whites(self) -> tuple[int, int] | None:
        """The warmest and the coolest white that all lights have, or None if some have only one.

        An effect that needs them and is on already goes on with those that it had then.
        """
        return self._whites

    @whites.setter
    def whites(self, whites: tuple[int, int] | None) -> None:
        self._whites = whites
        if whites and self._planner is not None and self._planner.course.spec.white:
            self._planner.follow(replace(self._planner.course, whites=whites))

    @property
    def master_speed(self) -> float:
        """How fast time runs for the whole strip, from 0.1 to 5 times (P2a)."""
        return self._master_speed

    @master_speed.setter
    def master_speed(self, speed: float) -> None:
        self._master_speed = _number("master_speed", speed, MIN_SPEED, MAX_SPEED)
        if self._planner is not None:
            self._planner.follow(replace(self._planner.course, speed=speed))

    def _change(
        self,
        spec: Spec,
        settings: Settings,
        motion: Motion,
        *,
        afresh: bool = False,
        fade_ms: float | None = None,
    ) -> None:
        """Take over a new look, and fade over to it if it differs from the old one right now."""
        old = self._draw()
        fade_ms = self.crossfade_ms if fade_ms is None else fade_ms
        planner = self._led(spec, settings, motion, afresh, fade_ms)
        if self._shown or self._strip_ms:  # else the strip is new, and all its lights are dark
            if self.native and not self._fade_left_ms:
                self._shown = old  # there may have been no frame for a long time
            self._before = self._shown or old
        self._changed_ms = self._strip_ms
        if planner is not self._planner:
            self._sent.clear()  # nobody knows how far the lights have come
            if planner is not None:
                # Neither can lights fade from a white to a colour if they make it with others.
                was_white = self._mired is not None
                cut = not fade_ms or (self.white_apart and was_white != planner.course.spec.white)
                planner.disturb(fade_ms / 1000, cut=cut)
        self._spec, self._settings, self._motion, self._planner = spec, settings, motion, planner
        if afresh:
            self._effect_ms = 0.0
            self._memory = Memory(0, ()) if isinstance(spec, EffectSpec) and spec.step else None
        if self._draw() != old:
            self._fade_left_ms = fade_ms

    def _led(
        self, spec: Spec, settings: Settings, motion: Motion, afresh: bool, fade_ms: float
    ) -> Planner | None:
        """Return who leads the lights from now on: nobody if the effect is made of frames."""
        if not isinstance(spec, NativeSpec):
            return None
        if self._planner is None or afresh:
            return Planner(self._course(spec, settings, motion, self._master_speed, self._seed))
        course = replace(self._planner.course, settings=settings, motion=motion)
        self._planner.follow(course, fade_ms / 1000)
        return self._planner

    def _course(
        self,
        spec: NativeSpec,
        settings: Settings,
        motion: Motion,
        speed: float,
        seed: int,
        shortest: float = shortest_fade(()),
    ) -> Course:
        return Course(
            spec,
            settings,
            motion,
            length=len(self.fixtures),
            speed=speed,
            shortest=shortest,
            seed=seed,
            wrap=self._wrap,
            whites=self._whites or USUAL_WHITES,
        )

    # --- playlists (ADR 0007) ---------------------------------------------------------------------

    @property
    def playlist(self) -> Playlist | None:
        """The playlist that is being played."""
        return self._playlist

    def play(self, playlist: Playlist | None) -> None:
        """Show the entries of a playlist one after another, from the beginning of the first.

        Settings that are changed in the meantime hold until the next entry. After the last round,
        the strip stays on the last entry. None ends a playlist and leaves its look as it is. Raises
        ``UnfitError`` if these lights cannot show one of the entries.
        """
        self._check_all(playlist)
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
        fade_ms = min(fade_ms, entry.ms)
        self._change(spec, entry.settings, entry.motion, afresh=afresh, fade_ms=fade_ms)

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
        if self._planner is not None:
            self._planner.let_pass(elapsed_ms / 1000)  # it knows of the master speed
            return
        assert isinstance(self._spec, EffectSpec)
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
        if self._planner is not None:
            return self._planner.colors
        assert isinstance(self._spec, EffectSpec)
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

    # --- fades (ADR 0013) -------------------------------------------------------------------------

    def let_pass(self, elapsed_ms: float) -> None:
        """Let time pass without a frame. Afterwards, a playlist may have another effect on."""
        _number("elapsed_ms", elapsed_ms, 0)
        if self._playlist is not None:
            elapsed_ms = self._play_on(self._playlist, elapsed_ms)
        self._pass(elapsed_ms)
        self._fade_left_ms = max(self._fade_left_ms - elapsed_ms, 0.0)

    def plan(
        self,
        lamps: Sequence[Lamp | None],
        level: Callable[[float], float] = lambda _: 1.0,
        *,
        times: Collection[float] = (),
    ) -> Plan:
        """Return which fades a native effect needs now, and when it needs the next ones.

        ``lamps`` has what is known of each fixture, or None for one that cannot be reached.
        ``level`` returns the master level in so many seconds, and ``times`` is how many seconds the
        lights took to answer lately. Ask again when a light has answered.
        """
        if self._planner is None:
            raise ValueError(f"{self._spec.name} is made of frames")
        self._planner.measure(shortest_fade(times))
        fades = self._planner.plan(lamps, level)
        # Whites that differ from light to light still are whites, so what counts is their middle.
        ends = [1e6 / kelvin for kelvin in self._planner.course.whites]
        self._mired = mean(ends) if self._planner.course.spec.white else None
        self._sent_white = None
        left = inf
        if self._playlist is not None:
            left = (self._playlist.entry(self._entry).ms - self._entry_ms) / 1000
        return Plan(fades, min(self._planner.wake, left), self._planner.course)

    def aim_again(self, seconds: float) -> None:
        """Give all lights of a native effect a new aim, because the master level changes.

        So many seconds from now, they have to be on the path again, in their new light.
        """
        if self._planner is not None:
            self._planner.disturb(seconds)

    # --- saved state ------------------------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """Return everything that is needed to go on from here, as plain JSON values (S9, H5)."""
        names, moves = (field.name for field in fields(Settings)), fields(Motion)
        memory, playlist, planner = self._memory, self._playlist, self._planner
        return {
            "effect": self.effect,
            **{name: to_json(getattr(self._settings, name)) for name in names},
            **{field.name: getattr(self._motion, field.name) for field in moves},
            "native": planner and {"phase": planner.phase, "shortest": planner.course.shortest},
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
        if a value is not valid, and ``UnfitError`` if these lights cannot show it any more.
        """
        spec = self.check(state.get("effect", SOLID))
        names = [field.name for field in fields(Settings) if field.name in state]
        settings = Settings(**{name: from_json(state[name]) for name in names})
        moves = [field.name for field in fields(Motion) if field.name in state]
        motion = Motion(**{name: state[name] for name in moves})
        master_speed = _number("master_speed", state.get("master_speed", 1.0), MIN_SPEED, MAX_SPEED)
        effect_ms = _number("effect_ms", state.get("effect_ms", 0.0), 0)
        strip_ms = _number("strip_ms", state.get("strip_ms", 0.0), 0)
        before = _frame("before", state.get("before", []), len(self.fixtures))
        changed_ms = _number("changed_ms", state.get("changed_ms", 0.0), 0, strip_ms)
        memory = _memory("memory", state.get("memory"))
        playlist, entry, entry_ms = _playlist("playlist", state.get("playlist"))
        self._check_all(playlist)
        seed = state.get("seed", 0)
        if not isinstance(seed, int):
            raise ValueError("seed must be a whole number")
        planner = None
        if isinstance(spec, NativeSpec):
            phase, shortest = _native("native", state.get("native"))
            course = self._course(spec, settings, motion, master_speed, seed, shortest=shortest)
            planner = Planner(course, phase)

        self._spec, self._settings, self._motion = spec, settings, motion
        self._planner, self._master_speed = planner, master_speed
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


def _native(name: str, value: object) -> tuple[float, float]:
    """Return how far a native effect had come, and the shortest fade that its lights needed."""
    match value:
        case None:
            return 0.0, shortest_fade(())
        case {"phase": phase, "shortest": shortest}:
            return _number("phase", phase, 0), _number("shortest", shortest, *_SHORTEST)
    raise ValueError(f"{name} must have a phase and the shortest fade")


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
