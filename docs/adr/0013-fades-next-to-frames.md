# ADR 0013: fades next to frames

Date: 26 December 2026 · Status: accepted · Scope: the engine and the loop of a strip

*Amended on 28 December 2026:* [ADR 0024](0024-the-legacy-family-is-removed.md) has removed the
family that this record puts native effects next to. Frames are for the fades of Solid now, and for
nothing else. And native effects do have ticks now, one of which can last a second or a minute
([ADR 0025](0025-the-tick-model.md)). They do not wait for the answers of their lights any more
([ADR 0027](0027-the-pace-you-set.md)). The loop still sleeps until a light needs something. "Tick
rate" is about frames, so it stays unavailable for them. Runner is called Runner Wave now
([ADR 0024](0024-the-legacy-family-is-removed.md#effects-with-another-name)).

## Decision

1. **There are two families of effects.** Those of WLED are made of frames, and stay exactly as they
   were. The native ones are FauxLed's own and are made of fades: a light is told a colour and how
   long to take, and does the rest by itself. The first three were Spread, Runner and Handover, and
   [ADR 0018](0018-the-native-catalogue.md) has all of them.
2. **They share one strip, one list and one loop.** A strip shows one effect at a time, and a
   playlist can mix them. In the list, the native ones come right after Solid.
3. **A native effect has no ticks.** The loop sleeps until a light needs a fade, has answered, or
   something was changed.
4. **It always waits for its lights**, whatever the delivery mode of the strip is. Their answers
   tell it when to go on.
5. **What means nothing for the effect that is on, is unavailable for as long.** These are the
   frame rate, the tick rate and the delivery mode for a native effect, and "Fades on time" for the
   others.

[ADR 0014](0014-knots-and-seconds-per-spot.md) says what a native effect is made of,
[ADR 0015](0015-when-a-light-gets-its-next-fade.md) when a light gets a command, and
[ADR 0016](0016-which-way-a-colour-takes.md) what it does in between. Codes such as K5 refer to
[requirements.md](../requirements.md).

## Why

The first real bulbs take 0.6 seconds to answer, and so they carry out one or two commands a second
([Benchmarks.md](../../Benchmarks.md)). Ten frames a second are far more than that. An effect of
frames gets through in pieces then, and nobody planned which ones. But a bulb can fade by itself,
smoothly and for as long as it is told.

[ADR 0008](0008-frame-rate-and-load.md#not-built) had seen that one command with a long transition
could take the place of many. It had left that out, because nobody knew what a bulb does if the next
command comes in the middle of a fade. That is still open. But an effect that is made of fades can
do with less than that: every command is meant for one moment, so a light that has done something
else in between is right again at the next one.

This is what eight lights get, with the settings that come with each effect:

| | Commands a second | What a light does |
|---|---|---|
| Rainbow, at ten frames a second | 80 | jumps or fades from frame to frame, and misses those it has no time for |
| Runner | 1.5 | fades from one colour of the palette to the next, all the time |
| Handover | 0.5 | comes up, goes down, and rests until its turn comes again |
| Spread | none | keeps its colour |

**Why WLED's effects stay.** They are what FauxLed promises, and few of them could do with so few
commands: at one frame a second,
[22 of 135 look right](0008-frame-rate-and-load.md#what-a-lower-rate-does-to-the-picture). Neither
the code of the effects nor the hashes of their frames have changed.

**Why one list.** An effect is something to choose, and the way in which it reaches the lights is
not. Everything else that a strip can do works with both: brightness, playlists, scenes, restarts and
the self-test. The names of native effects are none of WLED's, so a name always means one effect.
Since 27 December 2026, the names also say which family an effect belongs to
([ADR 0020](0020-the-legacy-prefix.md)).

## From one family to the other

| | What happens |
|---|---|
| To a native effect | Every light is told everything, and has 0.75 seconds to come to the path, or the transition that was asked for. |
| To an effect of WLED | The frames begin with what the lights should be showing, and fade over from there like after any other change. |
| From plain white light | There is a cut if the lights have a mode of their own for white, as there is to WLED's effects (S4). |

The strip does not know how far a light has come in its fade. So it tells it everything in the first
command, as it does to a light that joins in (S1).

## Entities that come and go

[ADR 0006](0006-wleds-controls-in-home-assistant.md) had a reason against that: if an automation
sets a control before it chooses the effect that has it, the control must not be missing. So
"Seconds per spot" and "Direction" always work, and wait for a native effect. The sliders for speed
and intensity stay too, although a native effect has neither.

The frame rate and the delivery mode are no part of a look. They would show something that is not
true: a native effect has no frames, and waits for its lights even in Send only. So they are
unavailable while one is on, and keep their settings. An action that sets one of them then does
nothing, because Home Assistant leaves out what is unavailable, without an error. The guide says so.

*Added on the same day:* Softness, Depth and Width are unavailable too while an effect is on that
does not have them. [ADR 0018](0018-the-native-catalogue.md#the-controls) says why.

## What it costs

Runner on eight lights takes 0.26 % of a processor core, with all of Home Assistant. Rainbow took
5.7 % on the same day and the same machine. Nearly all of the difference are the commands that
nobody has to send. The numbers were measured as in
[ADR 0008](0008-frame-rate-and-load.md#how-it-was-measured), but next to other programs and without
the compiled part of `ulid_transform`, so both are a little high.

**WLED's effects cost what they did.** Eight runs of Rainbow without this change took 5.5 to 6.0 %,
and eight with it 5.5 to 6.2 %. Measured alone, drawing a frame takes 0.01 ms longer, which would be
0.01 points.

*Added on the same day:* with the [whole catalogue](0018-the-native-catalogue.md), nothing about
this has changed. Eight runs of each version next to each other took 0.22 % with Runner, before and
after, and 5.0 % with Rainbow.

## The self-test

It plays the native effects too, and has one rule for all: a light passes if it could be reached,
answered during every effect and refused nothing. Two seconds are enough for that, because every
light is told something when an effect begins. How well the lights keep up with fades over a longer
time is what "Fades on time" says.

## Left open

- **No real bulb has shown a native effect yet.** All of this was tried with simulated ones. What
  they have to find out is in [ADR 0015](0015-when-a-light-gets-its-next-fade.md#left-open) and
  [ADR 0016](0016-which-way-a-colour-takes.md#left-open).
- **A benchmark for fades.** [Benchmarks.md](../../Benchmarks.md) counts frames, which says how fast
  a bulb takes commands. Nothing collects yet how well real bulbs keep up with fades.
