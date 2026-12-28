# ADR 0015: when a light gets its next fade

Date: 26 December 2026 · Status: accepted · Scope: `src/fauxled/planner.py`, and the fades in the
integration

*Amended on 28 December 2026:* **[ADR 0025](0025-the-tick-model.md) has taken the place of this
record.** A light is told something when a tick begins, and its transition ends with that tick. The
overlap of 0.2 seconds is gone, because the first real bulbs that anybody looked at do not need one.
What still holds is that an answer is a reason to look again, and that a late light skips what it
has missed. Everything below is about versions up to 0.6.0. Runner is called Runner Wave since then
([ADR 0024](0024-the-legacy-family-is-removed.md#effects-with-another-name)).

## Decision

1. **A light is told something when a knot has reached it**, when it has answered too late for that,
   and when somebody has changed something.
2. **It is then aimed at the first knot that is at least one busy time ahead**, and arrives there
   together with the path. The busy time is how long this light usually takes to answer.
3. **A late light skips what it has missed.** Nothing is stretched, no other light waits for it, and
   it is back on the path with its next fade. A light that is too slow for its next fade begins it
   earlier, if it has nothing to do until then.
4. **The answer of a light is a reason to look again.** This amends S6. A light still gets one
   command at a time, and nothing is queued: what it needs is worked out when it is free.
5. **A transition is 0.2 seconds longer than the way**, in steps of 0.1 seconds. The delay that all
   lights have in common is not made up for.

Codes such as S6 refer to [requirements.md](../requirements.md). Knots and spots are explained in
[ADR 0014](0014-knots-and-seconds-per-spot.md).

## Why S6 was not enough

S6 says that a light never gets a second command while one is under way, and that frames are
dropped. That is right for frames, because the next one comes a tenth of a second later. A native
effect has no next one for four seconds, or for a minute. A light that is still busy when its knot
is due would miss a whole fade, and stand still for as long.

So the loop does not only wait for the next knot. An answer, an error and a change wake it up too,
and then it decides anew for every light that is free. While a light is busy, nothing is kept for
it. That would be a queue, and out of date by the time the light is ready.

| What happened | What the light gets |
|---|---|
| A knot has reached it, and it is free | The next fade, all the way to the next knot |
| It has answered in time | Nothing. It is told when the knot comes. |
| It has answered too late | A shorter fade, to the first knot that it can still reach in time |
| The pace, the direction, a colour or the palette was changed | A new aim at once, in the new colours: the next knot. In an effect that stands still, no knot comes, so there it is the transition that was asked for, or 0.75 seconds. |
| The brightness of the strip was changed | A fade that is over after the transition that was asked for, or 0.75 seconds. It ends where the path is by then. |
| The strip was switched on, or the light was away or has refused a command | Everything, and 0.75 seconds to come to the path |
| It is busy while any of this happens | The same, as soon as it has answered |
| It rests between two knots of the same colour | Nothing |
| It rests, and takes longer to answer than its next fade lasts | That fade, so early that it has answered after three quarters of it |
| It has no adjustable white, and the effect is [made of whites](0018-the-native-catalogue.md#tide-and-whites) | Nothing |

- **One busy time ahead** means that a light has answered before it has to leave again. The next
  knot can be closer than that, and then it aims at the one after.
- **A light on its way to the right place is left alone.** If a change is none for this light, such
  as another pace while all colours are the same, it gets no command.
- **Without an answer**, the limits of [ADR 0003](0003-driving-real-lights.md#the-pace-of-a-light)
  hold: ten seconds for a command, a second for a report, and pauses after errors.
- **A light that cannot fade** jumps to the colour of a knot when that reaches it. It is always a
  little behind the others, but it does show the effect.
- **Between plain white and a colour there is a cut**, if the lights have a mode for each (S4). Then
  they go on from the place where the path is.

### Lights that are slower than a fade

*Added on the same day, with the [other native effects](0018-the-native-catalogue.md):* the rule had
a gap. It aims a light at the first knot that is at least one busy time ahead. In an effect that has
only two colours, or that lets a light rest, that knot can have the colour which the light has
already. Then it got no command, and at the next knot the same thing happened. The knots move apart
for lights that are slow, but not for a single one among ten or more, because the slowest tenth of
the answers does not count. So such a light stood still for good in Swell, Tide and Duet, and never
lit up in Handover. No test had seen it, because all lights of a strip had been equally slow there.

Now such a light sets out before the knot, for as long as it rests. The fade gets longer by that,
and ends where the path is. If a light does not rest in time, it still misses some of the knots, but
those that it reaches have different colours.

## The overlap

Without the 0.2 seconds, a light would be done when its next command is due, and stand still until
that has reached it. With them, it is still on its way. The price is that it never quite gets to a
colour: when it is sent on, 0.2 of 4.2 seconds are missing, which is a twentieth of the way. In a
fade of one second it is a sixth.

**It is only right for some bulbs.** The next command always comes in the middle of a fade now, and
what a bulb does then is up to its maker. This is for how much of the time simulated bulbs are
visibly off, which is 0.1 in Oklab. Five of them show Runner for 200 seconds, with the settings that
come with it, and answer after 0.6 seconds:

| In the middle of a fade, a bulb… | 0.2 s longer | As long as the way | 0.2 s shorter |
|---|---|---|---|
| goes on from the colour that it has | 0 % | 0 % | 0 % |
| jumps to the end of the old fade, and begins the new one | 0 % | 0 % | 0 % |
| finishes the old fade first | 95 % | 3 % | 0 % |
| ignores the new command | 74 % | 45 % | 0 % |
| jumps to the new colour | 40 % | 15 % | 0 % |

The third kind falls 0.2 seconds further behind with every fade. Without any overlap, the last three
are still off at times: a fade of 3.75 seconds is told as one of 3.8, so the next command still
comes in the middle of it. We have decided on the overlap because we expect the first kind, but
nobody has looked yet. If real bulbs turn out to be one of the last three, a transition should be a
tenth of a second shorter than the way. With that, none of them is ever off. If no pause is to be
seen without the overlap, it should go as well.

**The common delay** is how long every command takes to reach its light. If all are late by the
same half second, the whole wave is, and nobody can see that.

## What the tests show

The strips have 1, 2, 3, 5, 10 and 50 simulated bulbs, of each of the five kinds above. Answers take
between 0.3 and 0.7 seconds, or six in one of twenty cases.

- No bulb ever gets a second command before it has answered.
- After every answer, however late, it is brought back to the path within one fade and one busy
  time. It gets no command for that if it happens to have the colour of that knot already. None is
  forgotten, whatever it does with its commands, and one that is far slower than the others still
  takes part.
- As long as the answers come in time, every fade begins where the last one ended, none is shorter
  than the shortest one, and there are as many commands as the effect declares.
- In Runner, every light gets what the one before it got, exactly one spot later.
- It makes no difference when a strip begins: from any moment on, it does the same as one that has
  played from the start.

There are no golden frames for a native effect, because what a light shows in between is up to the
light. Instead, `tests/golden_traces.json` has who is told what, and when.

## How to see whether it works

- **"Fades on time"** counts the last hundred fades. One is on time if it begins no more than a
  tenth of a second late. One that has to be told again after an error is not.
- **"Knots skipped"** counts the changes of colour that a light has missed, because it was busy for
  longer than a fade.
- **The real pace** is an attribute of the same sensor, next to how many spots lie between knots.

## Left open

- **What real bulbs do in the middle of a fade.** Nobody has looked yet, and [the
  overlap](#the-overlap) depends on it. It is one number, `OVERLAP` in `planner.py`.
- **Colour and brightness can come one after the other.** For a Matter bulb, Home Assistant sends
  two commands, [as we have seen](0011-readback-or-send-only.md#what-home-assistant-waits-for). The
  brightness then trails the colour by half of the time that an answer takes.
