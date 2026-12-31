"""The engine: a strip that knows what to show, and what brings that to its lamps.

A ``Strip`` turns elapsed time into what every lamp has to do. It does no I/O and starts no tasks,
and it is not thread-safe: use it from one thread at a time. Solid is made of frames, for which
there is ``advance``. A native effect is made of ticks, for which there are ``let_pass`` and
``plan``, whenever a lamp needs something. ``advance`` works for these too: it shows what lamps
would do that are always on time.

An ``Engine`` plays the native effect of a strip on lamps. It is the only one that talks to their
drivers, and all it knows of them is in ``fauxled.driver``.
"""

import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, fields, replace
from math import inf
from typing import Any, Literal, NamedTuple

from fauxled.catalogue import Spec, find, find_saved
from fauxled.color import BLACK, RGB, ColorTemperature, crossfade, temperature_to_rgb
from fauxled.driver import Driver, Lamp
from fauxled.effect import SOLID, EffectSpec, Settings, from_json, plain_white, to_json
from fauxled.native import Course, Motion, NativeSpec
from fauxled.planner import Cue, Planner
from fauxled.playlist import Playlist

MIN_SPEED, MAX_SPEED = 0.1, 5.0  # the limits of the master speed (P2a)
MAX_FLOAT = sys.float_info.max  # leaves out infinity


def _full(_seconds: float) -> float:
    return 1.0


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


class Aim(NamedTuple):
    """Where a strip of frames gets to by itself, for lamps that can go there without any frames."""

    colors: tuple[RGB, ...]  # in the order of the strip
    white: ColorTemperature | None  # what all of them show then, if it is plain white light
    seconds: float  # how long the change to it takes, or has taken; 0 is a cut


@dataclass(frozen=True, slots=True)
class Plan:
    """What a native effect needs at one moment."""

    cues: tuple[Cue | None, ...]  # for each fixture, in the order of the strip
    wake: float  # after so many seconds, a light needs something else
    course: Course  # what is being played, and how fast that is


class Strip:
    """An ordered group of fixtures that behaves as one strip, one pixel each (R2)."""

    def __init__(
        self,
        fixtures: Iterable[str],
        *,
        seed: int = 0,
        crossfade_ms: float = 750,
        white_apart: bool = False,
        tolerance: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Start with plain light, which is the effect Solid in warm white.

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
        self.crossfade_ms = crossfade_ms
        self.white_apart = white_apart
        self._tolerance = tolerance
        self._clock = clock

        self._spec: Spec = find(SOLID)
        self._settings = Settings()
        self._motion = Motion()
        self._planner: Planner | None = None  # for a native effect
        self._master_speed = 1.0
        # The playlist, the number of the entry that is on, and how long it has been on.
        self._playlist: Playlist | None = None
        self._entry = 0
        self._entry_ms = 0.0

        self._last_tick: float | None = None
        self._fade_ms = 0.0  # how long the last crossfade takes,
        self._fade_left_ms = 0.0  # and how much of it is left
        self._shown: tuple[RGB, ...] | None = None
        self._mired: float | None = None  # what is shown, as long as it is plain white light
        self._sent: dict[str, RGB] = {}
        self._sent_white: ColorTemperature | None = None  # the temperature of the last frame

    # --- what it shows ----------------------------------------------------------------------------

    @property
    def effect(self) -> str:
        """The code of the active effect."""
        return self._spec.code

    @property
    def native(self) -> bool:
        """Whether the active effect is made of ticks, so that ``plan`` can be asked for them."""
        return self._planner is not None

    def select(self, effect: str) -> None:
        """Start an effect, given by its code or its name, from its beginning.

        All settings stay as they are. A playlist ends, because this is what the user wants to see
        now. Raises ``ValueError`` and changes nothing if there is no such effect.
        """
        spec = find(effect)
        self._playlist = None
        self._change(spec, self._settings, self._motion, afresh=True)

    def restart(self) -> None:
        """Start the active effect from its beginning again, with its settings; a playlist ends."""
        self._playlist = None
        self._change(self._spec, self._settings, self._motion, afresh=True)

    def fill(self) -> None:
        """Go on as if a native effect had come to all lights already, for whoever cannot wait."""
        if self._planner is not None:
            self._planner.fill()

    @property
    def settings(self) -> Settings:
        """The palette and the colours; assign a changed copy to change them."""
        return self._settings

    @settings.setter
    def settings(self, settings: Settings) -> None:
        if settings != self._settings:
            self._change(self._spec, settings, self._motion)

    @property
    def motion(self) -> Motion:
        """How native effects move; assign a changed copy to change it. Solid does not notice."""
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
    def master_speed(self) -> float:
        """How fast time runs for native effects, from 0.1 to 5 times (P2a)."""
        return self._master_speed

    @master_speed.setter
    def master_speed(self, speed: float) -> None:
        self._master_speed = _number("master_speed", speed, MIN_SPEED, MAX_SPEED)
        if self._planner is not None:
            self._planner.follow(replace(self._planner.course, speed=speed))

    @property
    def fading(self) -> bool:
        """Whether Solid is on its way from one look to another, so there is more to come."""
        return self._fade_left_ms > 0

    @property
    def aim(self) -> Aim:
        """What the lamps show once every crossfade is over. Until then, frames lead to it."""
        white = plain_white(self.effect, self._settings.color1)
        return Aim(self._draw(), white, self._fade_ms / 1000)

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
        old, begun = self._draw(), self._planner is not None and self._planner.phase > 0
        fade_ms = self.crossfade_ms if fade_ms is None else fade_ms
        shown = self._shown if self._planner is None else old
        planner = self._led(spec, settings, motion, afresh, fade_ms, shown)
        if self.native and (self._shown or begun) and not self._fade_left_ms:
            self._shown = old  # there may have been no frame for a long time
        if planner is not self._planner:
            self._sent.clear()  # nobody knows how far the lights have come
            # Lights cannot fade from a white to a colour if they make it with others.
            if planner and (not fade_ms or (self.white_apart and self._mired is not None)):
                planner.disturb(cut=True)
        # A native effect that begins comes to the lights one by one. That is its way to fade over.
        begins = planner is not None and planner is not self._planner
        self._spec, self._settings, self._motion, self._planner = spec, settings, motion, planner
        if begins:
            self._fade_left_ms = 0.0
        elif self._draw() != old:
            self._fade_ms = self._fade_left_ms = fade_ms

    def _led(
        self,
        spec: Spec,
        settings: Settings,
        motion: Motion,
        afresh: bool,
        fade_ms: float,
        shown: Sequence[RGB] | None,
    ) -> Planner | None:
        """Return who leads the lights from now on: nobody if that is Solid."""
        if not isinstance(spec, NativeSpec):
            return None
        if self._planner is None or afresh:
            course = self._course(spec, settings, motion, self._master_speed, self._seed)
            return Planner(course, before=shown)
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
    ) -> Course:
        length = len(self.fixtures)
        return Course(spec, settings, motion, length=length, speed=speed, seed=seed)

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
        if self._shown is None or cut:
            self._fade_ms = 0.0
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
        """Let time pass for the effect. In Solid, nothing depends on it."""
        if self._planner is not None:
            self._planner.let_pass(elapsed_ms / 1000)  # it knows of the master speed

    def _draw(self) -> tuple[RGB, ...]:
        """Return what the effect wants to show now, without any crossfade."""
        if self._planner is not None:
            return self._planner.colors
        assert isinstance(self._spec, EffectSpec)
        return self._spec.draw(self._settings, len(self.fixtures))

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

    # --- ticks (ADR 0025) -------------------------------------------------------------------------

    def let_pass(self, elapsed_ms: float) -> None:
        """Let time pass without a frame. Afterwards, a playlist may have another effect on."""
        _number("elapsed_ms", elapsed_ms, 0)
        if self._playlist is not None:
            elapsed_ms = self._play_on(self._playlist, elapsed_ms)
        self._pass(elapsed_ms)
        self._fade_left_ms = max(self._fade_left_ms - elapsed_ms, 0.0)

    def plan(self, lamps: Sequence[Lamp | None], level: Callable[[float], float] = _full) -> Plan:
        """Return what the lights have to be told now, and when to ask again at the latest.

        ``lamps`` has what is known of each light, or None for one that cannot be reached. ``level``
        returns the master level in so many seconds. Ask again when a light can be told something
        that it could not be told now, too.
        """
        if self._planner is None:
            raise ValueError(f"{self._spec.name} is made of frames")
        cues = self._planner.plan(lamps, level)
        self._mired = self._sent_white = None  # it only has colours
        left = inf
        if self._playlist is not None:
            left = (self._playlist.entry(self._entry).ms - self._entry_ms) / 1000
        return Plan(cues, min(self._planner.wake, left), self._planner.course)

    def aim_again(self, seconds: float) -> None:
        """Have all lights of a native effect take over another master level.

        So many seconds from now, they have it, as far as their ticks allow.
        """
        if self._planner is not None:
            self._planner.disturb(seconds)

    # --- saved state ------------------------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """Return everything that is needed to go on from here, as plain JSON values (S9, H5)."""
        names, moves = (field.name for field in fields(Settings)), fields(Motion)
        playlist, planner = self._playlist, self._planner
        return {
            "effect": self.effect,
            **{name: to_json(getattr(self._settings, name)) for name in names},
            **{field.name: getattr(self._motion, field.name) for field in moves},
            "native": planner and {"phase": planner.phase},
            "master_speed": self._master_speed,
            "seed": self._seed,
            "playlist": playlist
            and {**playlist.saved, "entry": self._entry, "entry_ms": self._entry_ms},
        }

    def restore(self, state: Mapping[str, Any]) -> None:
        """Go on from a saved state, and send every fixture its target again.

        What the state does not mention gets its default. Solid takes the place of an effect that
        FauxLed does not have any more, also in a playlist, and everything else stays as it was (ADR
        0024). Raises ``ValueError`` and changes nothing if a value is not valid.
        """
        spec = find_saved(state.get("effect", SOLID))
        # Up to 0.6.0, a strip had the speed and the intensity of WLED's effects. That intensity was
        # another one: it would make the glide of a native effect a snap.
        wled = {"intensity"} if "speed" in state else set()
        names = [field.name for field in fields(Settings) if field.name in state]
        settings = Settings(**{name: from_json(state[name]) for name in names})
        moves = [field.name for field in fields(Motion) if field.name in state.keys() - wled]
        motion = Motion(**{name: state[name] for name in moves})
        master_speed = _number("master_speed", state.get("master_speed", 1.0), MIN_SPEED, MAX_SPEED)
        playlist, entry, entry_ms = _playlist("playlist", state.get("playlist"), wled)
        seed = state.get("seed", 0)
        if not isinstance(seed, int):
            raise ValueError("seed must be a whole number")
        planner = None
        if isinstance(spec, NativeSpec):
            course = self._course(spec, settings, motion, master_speed, seed)
            planner = Planner(course, _phase("native", state.get("native")))

        self._spec, self._settings, self._motion = spec, settings, motion
        self._planner, self._master_speed, self._seed = planner, master_speed, seed
        self._playlist, self._entry, self._entry_ms = playlist, entry, entry_ms
        self._fade_ms = self._fade_left_ms = self.crossfade_ms
        self._sent.clear()


def _number(name: str, value: object, low: float, high: float = MAX_FLOAT) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
        limits = f"at least {low}" if high == MAX_FLOAT else f"from {low} to {high}"
        raise ValueError(f"{name} must be a number, {limits}")
    return value


def _phase(name: str, value: object) -> float:
    """Return how many ticks of a native effect have passed."""
    match value:
        case None:
            return 0.0
        case {"phase": phase}:  # up to 0.7.0, there was something about slow lights as well
            return _number("phase", phase, 0)
    raise ValueError(f"{name} must have a phase")


def _playlist(name: str, value: Any, wled: Set[str]) -> tuple[Playlist | None, int, float]:
    """Return a saved playlist, the number of the entry that was on, and how long it had been on."""
    if value is None:
        return None, 0, 0.0
    playlist = Playlist.load(value, without=wled)
    number, ms = value.get("entry", 0), value.get("entry_ms", 0.0)
    last = MAX_FLOAT if playlist.last is None else playlist.last
    if not isinstance(number, int):
        raise ValueError(f"the entry of a {name} must be a whole number")
    return playlist, int(_number("entry", number, 0, last)), _number("entry_ms", ms, 0)


# --- the lamps ------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Round[MessageT]:
    """What a plan becomes in the words of the backends: a message for each lamp, or None."""

    plan: Plan
    messages: tuple[MessageT | None, ...]


class Engine[MessageT]:
    """Plays the native effect of a strip on lamps, and is the only one that commands them.

    A round has three steps, because a backend may need them in different places: ``ask`` and
    ``tell`` belong where its drivers live, and ``plan`` is only computing. Whoever has a single
    thread calls ``drive``, which does all three.
    """

    def __init__(self, strip: Strip, drivers: Sequence[Driver[MessageT]]) -> None:
        """Take over the lamps of a strip, which have to be in its order."""
        if len(drivers) != len(strip.fixtures):
            raise ValueError("every fixture of the strip needs a driver")
        self.strip = strip
        self.drivers = drivers

    def ask(self) -> list[Lamp | None]:
        """Ask every driver how its lamp is doing."""
        return [driver.lamp() for driver in self.drivers]

    def plan(
        self, lamps: Sequence[Lamp | None], level: Callable[[float], float] = _full
    ) -> Round[MessageT]:
        """Work out what every lamp has to be told now, in the words of its backend."""
        plan = self.strip.plan(lamps, level)
        pairs = zip(self.drivers, plan.cues, strict=True)
        return Round(plan, tuple(cue and driver.translate(cue.command) for driver, cue in pairs))

    def tell(self, round_: Round[MessageT]) -> None:
        """Send what was worked out."""
        for driver, message in zip(self.drivers, round_.messages, strict=True):
            if message is not None:
                driver.send(message)

    def drive(self, level: Callable[[float], float] = _full) -> Plan:
        """Do a whole round. Do the next one after ``wake`` seconds, or on news of a lamp."""
        round_ = self.plan(self.ask(), level)
        self.tell(round_)
        return round_.plan
