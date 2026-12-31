"""The boundary between the engine and the lamps.

The engine decides which lamp is told what, and when. A backend gets it there: today that is Home
Assistant, in ``custom_components/fauxled``. It has a ``Driver`` for every lamp, which says what the
lamp can do and takes its commands.

Nothing on this side of the boundary knows a brand, a protocol or a service of Home Assistant, and
nothing on the other side knows an effect. So a new brand is a new backend, and no effect has to
change for it. docs/adr/0026 has the reasons, and what a new backend has to do.
"""

from dataclasses import dataclass
from enum import StrEnum
from math import floor
from typing import NamedTuple, Protocol

from fauxled.color import RGB, ColorTemperature

# --- what a lamp can do ---------------------------------------------------------------------------


class Mode(StrEnum):
    """A kind of light that a lamp can give."""

    COLOR = "color"  # any colour
    TEMPERATURE = "temperature"  # white of a temperature that it is told
    WHITE = "white"  # white of its own, brighter or darker


class Fading(NamedTuple):
    """How a lamp fades by itself. All of it is in seconds."""

    step: float  # a transition is a whole number of these
    shortest: float  # nobody knows what the lamp makes of a shorter one,
    longest: float  # or of a longer one

    def fit(self, seconds: float) -> float:
        """Return the longest transition that a lamp can be told and that is over in this time.

        It is 0 if there is none. Then the lamp does not fade.
        """
        steps = floor(min(seconds, self.longest) / self.step + 1e-6)
        fitting = round(steps * self.step, 6)
        return fitting if fitting >= self.shortest - 1e-9 else 0.0


@dataclass(frozen=True, slots=True)
class Abilities:
    """The capability record of a lamp: what its backend knows of it.

    Nothing has a default, because every one of them would be a guess about some brand.
    """

    modes: frozenset[Mode]
    fading: Fading | None  # None if it cannot fade, and only jumps
    levels: int  # the steps of its brightness, from the faintest light to the brightest
    # The seconds for which a command keeps the network that the lamps share. It only says in how
    # many steps a lamp goes that cannot fade, and never how long a tick is.
    airtime: float

    @property
    def white_apart(self) -> bool:
        """Whether it makes plain white in another way than colours, so it cannot fade over (S4)."""
        return self.modes >= {Mode.COLOR, Mode.TEMPERATURE}

    def level(self, light: float) -> float:
        """Return the nearest brightness that the lamp has, 0-1.

        It is never dark. A lamp only goes out for an effect that wants it to.
        """
        return max(round(light * self.levels), 1) / self.levels


# --- what goes to and fro -------------------------------------------------------------------------


class Lamp(NamedTuple):
    """How a lamp is doing at this moment, for the engine to decide what comes next."""

    abilities: Abilities
    # It can be told something, even if it has not answered its last command yet. It cannot while it
    # answers nothing any more, or has a rest because it has refused something.
    free: bool = True
    known: bool = True  # if not, nobody knows what it shows, and it has to be told everything
    busy: float | None = None  # the seconds that it usually takes to answer, once it has done so


class Command(NamedTuple):
    """What a lamp is told. What is None stays as it is, and must not be sent."""

    color: RGB | None = None  # at full value: how bright it has to be is not part of it
    level: float | None = None  # how bright, up to 1; 0 is no light at all, so the lamp is off
    transition: float | None = None  # seconds; 0 is at once, None is for a lamp that cannot fade
    white: ColorTemperature | None = None  # the temperature of the colour, if it is plain white
    anew: bool = False  # nobody knows what the lamp shows, so nothing may be left out


class Driver[MessageT](Protocol):
    """The way to one lamp. A backend has one of these for each.

    The contract of the engine:

    - A lamp gets the command of a tick when that begins, whether or not it has answered the one
      before. No answer makes a tick longer.
    - It gets one command for a tick, or several one after another if it cannot do the fade in one
      go. None is ever queued for it. A lamp that is not ``free`` is left out, and what it has
      missed is not made up for.
    - A transition fits what the lamp can do, and is over when its next command comes.
    - A lamp goes dark with a level of 0, which has no colour with it. Not every lamp can fade that
      far. So one that fades is told its faintest light first, and the 0 after that.
    - The first command that has light in it again has both a colour and a level.
    - Whatever has not changed is None.

    And that of a driver:

    - None of these methods waits for the lamp, or raises an error. What has become of a command
      shows in the next ``lamp()``. If it was refused, ``known`` is false.
    - It takes a command while others are still under way, and keeps them in their order. How many
      that can be is for the driver to say: a lamp that leaves too many of them unanswered is not
      ``free`` until it has answered one.
    - A lamp that is off is switched on first, by itself, and gets its colour and its level once it
      is on. Not every lamp takes these while it is off, and some of them say that they have. All of
      that is over when the transition of the command would have been, if the lamp is quick enough.
      What comes in the meantime takes the place of what it has yet to hear. But a slow lamp still
      gets a level, and only then goes off again: otherwise nobody would ever see its light.
    - It wakes up whoever runs the engine when its lamp is free again, has refused a command, has
      come back or has gone.
    - It sends nothing that nobody has asked for. Above all, a colour without a level leaves the
      brightness of the lamp alone, and a lamp that is off stays off until it gets another level.
    - A level of 0 makes the lamp really dark, and not only faint. It gets there within the
      transition if it can, and at once if not.
    - A lamp that gets a command while it fades goes on from the colour that it has by then.
    - What a lamp cannot show is replaced by whatever comes closest to it.
    """

    def lamp(self) -> Lamp | None:
        """Say how the lamp is doing; None if it cannot be reached or driven."""

    def translate(self, command: Command) -> MessageT | None:
        """Put a command in the words of the backend; None if the lamp has nothing to do for it.

        This is only computing, so another thread may do it. Whatever it returns is sent.
        """

    def send(self, message: MessageT) -> None:
        """Set a translated command on its way."""
