# ADR 0025: one command for each light in each tick

Date: 28 December 2026 · Status: accepted · Scope: `native.py`, `ring.py`, `planner.py` and
`natives/` in `src/fauxled/`, and the controls of the native effects

*Amended later on 28 December 2026:* [ADR 0027](0027-the-pace-you-set.md) makes a tick as long as
somebody has chosen. Up to 0.7.0, the answers of the lights and how many of them there are could
make it longer. It has also added Runner Dark and Runner Random, and with them a look that is dark.
Decision 7, [how long a tick is](#how-long-a-tick-is), what becomes of
[late lights](#lights-that-are-late-gone-or-refuse), [the effects](#the-effects) and
[what is left open](#left-open) are as they are since then. Runner Wave was called Runner up to
0.8.0 ([ADR 0024](0024-the-legacy-family-is-removed.md#effects-with-another-name)), and this record
has the new name.

## Decision

1. **Time is a grid of ticks.** A tick is a time in seconds, such as 1, 0.5 or 2.5. In a tick, a
   light gets one command at most: a colour, a brightness or both, and how long to take.
2. **The transition is the intensity of an effect.** At the intensity 0, a light fades for the whole
   tick, and at 255 for 0.3 seconds. It never fades for longer than the tick.
3. **Neighbours are one tick apart**, so a colour goes from light to light. When an effect begins,
   it comes to them in the same way: to one light in the first tick, to two in the second one, and
   so on. Until then, a light is not told anything.
4. **A palette becomes a ring of colours that are equally far apart.** For a rainbow, they are
   red, yellow, green, cyan, blue and magenta.
5. **Only an effect that is made of light says how bright a light is.** Runner Wave does not. Candle
   and the auroras do, in the same command as the colour.
6. **A light that shows what it has to show already gets no command.**
7. **A tick is as long as somebody wants**, and at least half a second. Nothing that the lights or
   their network need makes it longer ([ADR 0027](0027-the-pace-you-set.md)).
8. **An effect is a pure function** of what was chosen, a light and the number of a tick. It knows
   nothing about lights. What they can do is up to the engine and its backends
   ([ADR 0026](0026-the-engine-and-its-backends.md)).

This takes the place of the knots of [ADR 0014](0014-knots-and-seconds-per-spot.md), of the aiming
in [ADR 0015](0015-when-a-light-gets-its-next-fade.md) and of
[the palette compiler](0017-the-palette-compiler.md). Codes such as S5 refer to
[requirements.md](../requirements.md).

## Why

On real bulbs, our native effects had looked jagged. So on 28 December 2026, a rainbow was sent
along five KAJPLATS bulbs by hand, with nothing but `light.turn_on` for each bulb:

| Six colours, 60 degrees apart, and a tick of a second | What one saw |
|---|---|
| With a transition of 1 second | It was completely smooth. The hue turned by 60 degrees a second, and nothing jumped. |
| With a transition of 0.3 seconds | Every tick was a snap with a soft edge, and then a rest. |

In 45 seconds, that were 215 commands: 1, 2, 3 and 4 in the first four ticks, and then 5 in every
tick. The bulbs kept up with all of them. Four things follow from it:

- **A transition has to be as long as the tick** for a light that never stands still.
- **Fades need no overlap.** A command that arrives as the last fade ends goes on from the colour
  that the bulb has by then. ADR 0015 had made every transition 0.2 seconds longer than needed.
- **The brightness was never touched**, and that is why nothing looked jagged. Up to 0.6.0, Runner
  Wave told the lights the brightness of every colour of its palette as well.
- **Equal steps look even.** The knots of a palette were at uneven distances, so a colour hurried
  here and waited there.

The rest is Sander's rule: one command per bulb per tick, and the transition time is the intensity.
It is also much simpler. There are no knots, no aims, no compiler and no load budget any more, and
every effect sends its commands in the same way.

## A tick

An effect answers one question: what does this light show at the end of this tick?

```text
look(course, lamp, tick)  →  colour, brightness or None
```

These are the first ticks of Runner Wave. An empty place is a light that has not been told anything:

| Tick | Light 1 | Light 2 | Light 3 | Light 4 | Light 5 |
|---|---|---|---|---|---|
| 1 | red | | | | |
| 2 | yellow | red | | | |
| 3 | green | yellow | red | | |
| 4 | cyan | green | yellow | red | |
| 5 | blue | cyan | green | yellow | red |
| 6 | magenta | blue | cyan | green | yellow |

- **The first command has the brightness of the strip**, because nobody else tells the light. After
  that, it is left out as long as it does not change. The slider of the strip still works (S5).
- **All commands of a tick are sent at once**, one for each light. Up to 0.6.0, the auroras spread
  them over the time of a fade. Then no two lights would change together, and nobody could see a
  wave go from one to the next.
- **Coming in one by one is for a beginning only.** A strip that is switched on again or comes back
  after a restart goes on where it was, with all lights. So does the self-test, which has no time to
  wait.
- **It works with a real clock, too.** The clock of the tests is made up. So we have also run it in
  a Home Assistant of its own, with five simulated bulbs. Each of them got one command in every
  tick, no more than 8 milliseconds after it had begun. Changing something 78 times in half a minute
  made no difference to that.

## How long a tick is

It is the seconds per spot that somebody has chosen, divided by the master speed and rounded to a
tenth of a second. It is at least half a second, so that nothing can
[flash too often](#why-half-a-second).

- **It is the same for all effects**, and every light gets one command in it at most. So the most
  that an effect can send follows from the pace and the number of lights alone.
  [ADR 0027](0027-the-pace-you-set.md#the-pace) has a table.
- **It is a whole number of tenths**, because the bulbs that we know count the seconds of a fade in
  tenths. In a tick of 0.75 seconds they could only fade for 0.7, and would stand still at the end
  of each one. A run with real clocks and simulated bulbs has shown that.
- **The sensor "Fades on time" says how long a tick is.**

**Up to 0.7.0, it could be longer than somebody had chosen.** It also was at least a tenth more than
nine out of ten answers took, because no light got a command before it had answered the last one,
and 0.1 seconds for each light, so that their network could carry it. So five bulbs that take 0.6
seconds to answer had no tick of less than 0.7, and twenty lights none of less than two.
[ADR 0027](0027-the-pace-you-set.md#why) says why that is gone.

### Why half a second

More than three flashes a second are [too many](../guide.md#flashing). A flash is a rise by a tenth
of white and a fall again, of one light or of all of them together. Both can happen in one tick: on
the way from red to green, a light passes yellow, which is brighter than either. And as all lights
change together, the whole strip gets a little darker in the middle of a tick, and brighter again.

But there is only one such peak in a tick. A second touches three ticks of half a second at most,
and four that are any shorter. So half a second is the shortest one. That there is only one peak is
no law, though, and just what all the colours do that we have tried. So we have also counted, in the
four effects that there were, with random settings and on simulated strips of 1 to 20 lights that
fade or jump:

| 4,400 settings each | None or one | Two | Three | More |
|---|---|---|---|---|
| Ticks of half a second | 3,730 | 640 | 30 | 0 |
| Ticks of a second | 4,274 | 126 | 0 | 0 |

These are the most flashes that there were in any second.
[ADR 0027](0027-the-pace-you-set.md#runner-dark) has the numbers with Runner Dark, and
[with Runner Random](0027-the-pace-you-set.md#runner-random).

## The intensity

```text
transition = tick − (tick − 0.3) × intensity ÷ 255
```

Then it is made shorter, if need be, until the light can be told that number: a tenth of a second is
the smallest step of the bulbs that we know. [The guide](../guide.md#intensity) has a table.

- **It starts at 0**, which is what looked smooth.
- **More of it never makes a transition longer**, and none is longer than its tick. So a light has
  come to rest when its next command arrives.
- **0.3 seconds are the least**, because that is the shortest fade that somebody has seen a bulb do.
- **In Candle, it also says how much the flame flickers.** That is what the intensity of a candle
  has always been.

## The ring

An effect declares how many colours it wants to have, and gets them from the palette
([`ring.py`](../../src/fauxled/ring.py)). They are equally far apart on the way through the palette,
measured round the colour circle. Where the palette has its colours is of no interest: WLED's
Rainbow has three between red and yellow, and none that is cyan. Six colours make 60 degrees for
each step of any rainbow, whichever of WLED's it is.

- **They are full colours.** How bright a palette is somewhere does not belong to a wave of colours.
  So a palette with dark parts is brighter in Runner Wave than it was, and black gaps are left out.
- **The ring has no end.** Either the last colour of the palette leads to the first one, or the way
  goes back. `* Random Cycle` has another ring in every round.
- **Between two neighbours, the way of a bulb hardly matters.** FauxLed reckons with the way round
  the colour circle. A bulb that goes straight to a point in the CIE diagram is never more than 0.10
  away from it in Oklab, which is where one begins to see something
  ([ADR 0016](0016-which-way-a-colour-takes.md)).

The auroras do not have a ring. They go to and fro through their palette, and take its brightness
too, because they are made of light.

## Lights that are late, gone or refuse

| What happens | What the light gets |
|---|---|
| It has not answered its last command yet, or its last two | The usual command, when the tick begins |
| It has answered none of its last three | Nothing. The ticks that it misses are counted as skipped. |
| Then it answers one of them | A shorter fade, for what is left of the tick. If that is less than its shortest fade, it takes part again in the next one. |
| It refuses a command | All of it once more, when it is free again. This is the only time that a light hears of a tick twice by itself. |
| It was away, or the strip was off | Everything, right now. In a long tick, it is where it belongs after 0.75 seconds, and goes on from there. |

No other light waits for it, and nothing is made up for.

## When somebody changes something

- **It shows with the next tick.** A light that was told something in this one is left alone until
  then. But if the next tick is more than 1.5 seconds away, nobody wants to wait for that, and the
  light is told once more. Then it takes as long as the transition that was asked for, or 0.75
  seconds, and at most 10.
- **Another pace makes nothing jump.** What is left of the tick gets longer or shorter by as much.
- **Another effect begins with its first tick.** The lights that it has not come to yet stay as they
  were. That is its way to fade over.
- **Between plain white and colours, a light jumps**, if it makes them in different ways (S4).

## The effects

| Effect | What a light shows in a tick |
|---|---|
| Runner Wave | The next one of six colours. The light after it gets the same one a tick later. |
| Runner Dark | One of six colours if the spot has come to it, and otherwise nothing: it is dark ([ADR 0027](0027-the-pace-you-set.md#runner-dark)). |
| Runner Random | The same, but in a colour that this light has drawn by chance ([ADR 0027](0027-the-pace-you-set.md#runner-random)) |
| Candle | The first colour, as bright as chance decides. The lower the flame ducks, the closer it comes to the second colour. All lights share a flame, or every few of them have one of their own. |
| Aurora (native), Aurora 2 (native) | The colour that the light before it had, as bright as two swells make it that drift against each other. Both repeat themselves after 240 ticks. |

Candle is new. It was written from the descriptions of WLED's Candle and Candle Multi in
[wled-1d-effects.md](../wled-1d-effects.md), and from nothing else. The width decides which of the
two it is.

## What is different from before

- **A colour stays one second instead of four**, if nobody has chosen a pace. A strip that has saved
  its four seconds keeps them.
- **It never shows fewer colours because of its pace.** In 0.7.0 it got slower instead, and since
  [ADR 0027](0027-the-pace-you-set.md) it does not even do that.
- **There are more commands.** Five lights got at most five a second before, and now it is up to
  ten.

## Left open

- **How each effect looks on real bulbs.** The recipe was sent to them by hand. Since then, 0.7.0
  has run on the same five bulbs, and apart from the timing it worked much better than what was
  there before. Which effects that goes for, we have not written down.
- **How many commands a network carries.** The five bulbs have carried 7.5 a second in
  [the benchmark](../../Benchmarks.md). With ticks of half a second, they get up to ten.
  [ADR 0027](0027-the-pace-you-set.md#left-open) says what is known of that.
- **The brightness of an aurora.** Animating it is what looked jagged before. Now it changes evenly
  over a whole tick, which may be all that was missing. Nobody has looked yet.
