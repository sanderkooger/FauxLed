# ADR 0027: the pace that you set is the pace that you get

Date: 28 December 2026 · Status: accepted · Scope: `native.py`, `planner.py`, `engine.py` and
`driver.py` in `src/fauxled/`, `fixture.py` in the integration, and the effects Runner Dark and
Runner Random

This amends [ADR 0025](0025-the-tick-model.md), which says what a tick is, and the contract in
[ADR 0026](0026-the-engine-and-its-backends.md).

*Amended later on 28 December 2026:* This record has the names that the effects have now. In 0.8.0,
Runner Dark was called Dark Runner, and Runner Wave was called Runner
([ADR 0024](0024-the-legacy-family-is-removed.md#effects-with-another-name)).
[Runner Random](#runner-random) is new since then.

*Amended on 29 December 2026:* In Runner Random, every light that the spot comes to draws a colour.
In 0.9.0, a spot drew one for its whole way. Decision 5, [that section](#runner-random) with its
numbers, and [what else we thought of](#what-else-we-thought-of) are as they are since 0.9.1.

*Amended on 31 December 2026:* A light that is off gets [three commands](#dark) in the tick in which
it lights up, and not one. Bulbs that lose a colour while they are off are the reason
([ADR 0003](0003-driving-real-lights.md#on-first)).

## Decision

1. **A tick is as long as somebody wants**: the seconds per spot, divided by the master speed and
   rounded to a tenth of a second. It is at least half a second. Nothing else makes it longer,
   neither the answers of the lights nor how many of them there are.
2. **A light gets its command when the tick begins**, whether or not it has answered the one before.
   It is still one at most for each light and tick, and none is ever queued.
3. **A light is left out when it has gone silent**, which means that it has answered none of its
   last three commands. As soon as it answers one, it takes part again. What it has missed is not
   made up for. The same goes for a light that cannot be reached, or that has a rest after it has
   refused something.
4. **An effect can want a light to be dark.** Then the light is really off. If it can fade, it goes
   down to its faintest light first, and is switched off when the next tick begins. The strip itself
   stays on.
5. **Runner Dark is the first effect that does.** One spot of light runs from light to light, and
   all the others are off. Runner Random is the second one: it runs in the same way, and every light
   that the spot comes to draws its colour by chance.

Codes such as S6 refer to [requirements.md](../requirements.md).

## Why

Sander has run version 0.7.0 on the five KAJPLATS bulbs: "Aside from timing this seems to work much
better." And about the timing: "When set .5 i expect each light to switch color every half a
second." What came instead was a change every 0.7 to 0.8 seconds.

FauxLed had made the ticks longer on purpose. No light was told anything before it had answered
(S6), and these bulbs take about 0.6 seconds for that. So a tick lasted a tenth longer than nine out
of ten answers took. It also had 0.1 seconds for each light, to go easy on the network. Two things
that were tried on the same bulbs since say that there is no need to wait:

- **A call with a transition returns after about 120 milliseconds.** What takes long is the state
  that the bulb reports.
- **A command in the middle of a fade does no harm.** The bulb goes on from the colour that it has
  by then.

So the answer of a bulb says little about when it can take its next command. And even where a
network is too slow for a pace, whoever has chosen it should see that pace, with a gap here and
there, and not another one.

## The pace

```text
tick = seconds per spot ÷ master speed, in whole tenths of a second, but at least 0.5
```

All lights get at most one command in each of them. So how many there are in a second follows from
the lights and the pace:

| Lights | Commands a second, at 0.5 s | At 1 s | At 2 s |
|---|---|---|---|
| 1 | 2 | 1 | 0.5 |
| 5 | 10 | 5 | 2.5 |
| 10 | 20 | 10 | 5 |
| 20 | 40 | 20 | 10 |
| 50 | 100 | 50 | 25 |

- **This is the most that there can be.** A light that shows what it has to show already gets none.
  Runner Dark and Runner Random need three in a tick for the whole strip, and six at most if they
  have two spots.
- **Half a second stays the shortest tick**, because of
  [flashes](0025-the-tick-model.md#why-half-a-second) and not because of the lights.
- **Every tick is a whole number of tenths.** Bulbs that count the seconds of a fade in tenths would
  stand still for a moment at the end of any other. At a master speed of 1.5, a tick of a second
  lasts 0.7 seconds now, and not 0.67.
- **`airtime`, the 0.1 seconds for each light, has less to say.** It only decides in how many steps
  a light goes that cannot fade.

It works with a real clock, too. In a Home Assistant of its own, five simulated bulbs that take 0.55
to 0.85 seconds to answer were asked for half a second. In half a minute, each of them got one
command in every tick, no more than 6 milliseconds after it had begun.

## When the lights cannot keep up

Without any limit, a network that is too slow would get further and further behind. So there is one,
and to find it, five simulated lights had to play Runner Wave for 50 seconds, at half a second per
spot:

| How the lights answer | Unanswered commands, at most | Colours a second for each light | Ticks skipped | Behind by |
|---|---|---|---|---|
| Each by itself, after about 0.6 s | 1 | 1.40 | 178 of 592 | 0.6 s |
| | 2, 3 or 4 | 2.00 | 0 of 595 | 0.6 s |
| Each by itself, after up to 1.9 s | 1 | 1.39 | 182 of 593 | 0.6 s |
| | 2 | 1.99 | 6 of 595 | 0.6 s |
| | 3 or 4 | 2.00 | 0 of 595 | 0.6 s |
| One after another, 0.133 s for each command | 1 | 1.50 | 142 of 592 | 0.6 s |
| | 2 | 1.50 | 137 of 592 | 1.2 s |
| | 3 | 1.50 | 131 of 591 | 1.9 s |
| | 4 | 1.50 | 127 of 592 | 2.6 s |
| | any number | 2.00 | 0 of 595 | up to 20 s, and more every second |

- **Where the lights keep up, a limit costs nothing**, as long as it is more than one.
- **Where they do not, it says how far they may fall behind.** A higher one gets not a single colour
  more to them. It only makes everything later: also what somebody changes, and switching off.
- **Three is the least that gets over a few slow answers.** So it is three.
- **One at a time was tried again on 31 December 2026**, because plain light does that now
  ([ADR 0003](0003-driving-real-lights.md#plain-light-needs-no-frames)). If the answer to a single
  command gets lost, such a light keeps its old colour for ten seconds, until the command counts as
  failed. With a limit of two or three, it goes on with the next tick. So it is still three.
- **A brightness does not overtake a colour that came with another one.** *(Since 31 December
  2026.)* Home Assistant's integration for Matter makes two commands of a colour with a brightness,
  and sends the second when the first is answered. If the next tick only had a brightness, a slow
  light could get that in between, and go back to the old one after it. So this one waits for the
  answer, but for no longer than two seconds.

The numbers that a strip has about itself mean this now:

| | What it says |
|---|---|
| "Fades on time" | How many of the last hundred commands were sent when their tick began. A slow answer is not a late fade any more. |
| `ticks_skipped` | What the lights have missed, because they had gone silent or had refused a command |
| "Highest latency" | How long the lights take to answer, as before. It does not slow anything down. |

- **A command that switches a light off keeps its place.** It waits until the ones before it are
  answered, and the ones after it wait for it. If a late `turn_on` came after it, the light would go
  on again, and stay on.
- **The delivery mode makes no difference** while a native effect is on. Nobody waits in either. So
  the list stays unavailable then. This is the third mode that
  [ADR 0011](0011-readback-or-send-only.md#left-open) had left open, with a limit of its own.
- **Solid is as it was.** It is made of frames, and there a light still gets one command at a time.
  *(Since 31 December 2026, most lights need
  [no frames](0003-driving-real-lights.md#plain-light-needs-no-frames) for it.)*

## Dark

An effect returns `DARK` for a light that has to be off. Up to 0.7.0, no effect could say that, and
the least that a light got was its faintest light. That has not changed for any other look: in the
valleys of an aurora, lights still glow.

| When | What the light is told |
|---|---|
| In the tick in which it goes dark | To fade to its faintest light, for as long as every other fade of the tick |
| When the next one begins | To switch off, as soon as that fade is over |
| When it gets light again | To come on, then its colour, and then its brightness, in what is left of the tick |

*Amended on 31 December 2026:* the last two rows. Up to 0.12.1, a light was switched off when the
tick began, even if its fade began late because it had been slow to answer. And it got its colour
and its brightness with one command, while it was still off.

- **Why not at once.** Home Assistant can switch a light off with a transition, but its integration
  for Matter leaves that out. We have read that in 2026.2.3, 2026.10.4 and 2026.12.3. The spot would
  be gone before the next light has begun to glow. And a brightness of 0 becomes the same command.
- **In a long tick, a light does not glow until the end.** If its fade is over more than 1.5 seconds
  before the next tick, it is switched off right then. This is one of the few cases in which a light
  gets two commands in a tick.
- **A light that cannot fade is switched off at once.** So is one if nobody knows what it shows.
- **The strip stays on.** Its state, its brightness and its colours are what they were. Whoever
  switches it off switches off all of its lights, as always.
- **A light that is slow to answer lights up late.** It hears of its brightness after its second
  answer. If the spot has gone on by then, the light still shows it, and gets faint and goes off
  after that. In our simulation, every light showed every spot with answers after up to 0.6 seconds
  and ticks of half a second, and after up to 1.6 with ticks of a second. With slower ones, up to
  1.2 and 2 seconds, it was about every second spot or more. A light that is so slow can still be on
  when the spot comes back. Then it stays on, and gets the next colour.

## Runner Dark

These are its first ticks. An empty place is a light that has not been told anything yet:

| Tick | Light 1 | Light 2 | Light 3 | Light 4 | Light 5 |
|---|---|---|---|---|---|
| 1 | red | | | | |
| 2 | dark | red | | | |
| 3 | dark | dark | red | | |
| 4 | dark | dark | dark | red | |
| 5 | dark | dark | dark | dark | red |
| 6 | yellow | dark | dark | dark | dark |

- **A spot keeps its colour on its way.** The next one has the next colour of the ring, the same six
  as in Runner Wave. So on five lights, a rainbow takes 30 ticks.
- **Back and forth, it turns round** at the ends, and has the next colour on its way back. The
  lights at the ends are lit once each time, and not twice.
- **From the middle or from the ends, there are two spots**, one for each half of the strip.
- **It begins like every other effect**, light by light. Until the first spot has come by, a light
  stays as it was.

A light that goes on and off is the strongest flash that there is. So we have counted once more, as
in [ADR 0025](0025-the-tick-model.md#why-half-a-second), and now in all five native effects that
there were. These are the most flashes that there were in any second:

| 4,400 settings each | None or one | Two | Three | More |
|---|---|---|---|---|
| Ticks of half a second | 3,483 | 758 | 159 | 0 |
| Ticks of a second | 4,074 | 326 | 0 | 0 |

## Runner Random

Whoever has seen Runner Dark may like its spot, and wish that it did not have the colours of a
rainbow one after another. So there is an effect in which every light that the spot comes to draws
its colour by chance. All else is as in Runner Dark, and only the palette decides what a light can
draw:

| Palette | What there is to draw | How |
|---|---|---|
| Any one that is stored, such as Rainbow | The six colours of its ring | Chance alone, so the same one can come again at once |
| `* Random Cycle` | The six of its ring, and six others after every six ticks | The same |
| `* Color 1`, `* Colors 1&2`, `* Color Gradient`, `* Colors Only` | The strip's own colours that it is made of, but not black, and nothing between them | The same |
| Any of these with only two colours, such as Christmas | These two | They take turns, and chance decides which one begins |
| `Default`, once somebody has chosen the first or the second colour of the strip | These two, or only one if the other is black | Chance alone |
| `Default` on a strip where nobody has | The same as with Rainbow | The same as with Rainbow |

- **Every tick has a colour of its own.** It follows from the number of the tick and from the seed
  of the strip, and from nothing else. So the effect still is a pure function, and neither a restart
  nor another pace changes what is drawn. Both halves of a strip have the same colour.
- **Two colours take turns**, from one tick to the next. So it makes no difference where the spot
  runs, or whether somebody sends it somewhere else on its way. But if it always takes an even
  number of ticks until it is back at a light, that light has the same one of the two every time.
  That is so on a strip of six lights, for example, and back and forth on any that has more than
  one.
- **With `Default`, chance alone decides between two colours as well.** If those of a strip took
  turns there, nothing would be random.
- **`Default` is a rainbow until somebody has chosen a colour.** A new strip is warm white, and its
  second colour is black. So all lights would be white, and nobody would see what the effect does.
  Whoever wants that white and nothing else can have it with `* Color 1`. The rule is in
  `Course.palette`, and holds for every effect that declares a palette and both of these colours.
  *(Amended on 30 December 2026: up to 0.10.0,
  [a new strip was orange](0010-colour-temperature.md#what-a-new-strip-shows), and many have saved
  that. A strip does not know whether somebody has chosen what it began with. So both that orange
  and the 2000 K count as not chosen.)*
- **Colours count as one if they are less than a degree apart** on the colour circle. The ring of
  WLED's palette Aurora has two of these, `#01FF8C` and `#02FF8C`. If they counted as two, this
  green would come twice as often as any other colour.
- **The colour picker of the strip is there while it matters**, which is with `Default` and with the
  palettes that are made of the strip's own colours.

Its lights go on and off like those of Runner Dark. We have counted its flashes all the same, in
4,400 settings of this effect alone for each of the two paces:

| 4,400 settings each | None or one | Two | Three | More |
|---|---|---|---|---|
| Ticks of half a second | 2,854 | 1,285 | 261 | 0 |
| Ticks of a second | 3,725 | 675 | 0 | 0 |

## What else we thought of

- **Colours by chance in Runner Dark itself**, with a control for them. After a look at it, Sander
  wants to keep its colours in their order. Two effects need no control, and their names say which
  is which.
- **Making the ticks longer once some are skipped.** Then the pace would be another one than
  somebody has set, again. The sensor says that something is skipped, and everybody can choose a
  slower pace.
- **Leaving lights at their faintest instead of switching them off.** That is one command less, but
  a bulb at its faintest can be seen in a dark room.
- **A spot that keeps the colour that it has drawn.** Runner Random was like that in 0.9.0, because
  a spot with another colour in every tick might not seem to run. But then it "does the exact same
  thing as the dark runner", as Sander said, and only its colours came in another order. What was
  asked for is this: "every time a spot comes on it takes a random color out of the palette".
- **Never the same colour twice in a row, also with more than two.** The spots of 0.9.0 drew theirs
  like that. Now chance decides alone, as it was asked for. With six colours, one light in six has
  the colour of the one before it.

## Left open

- **How well the pace is kept on real bulbs.** Version 0.8.0 has run on them, with Runner Dark, and
  what came of it is not written down yet. Nor is how Runner Random looks on them. All numbers in
  this record come from simulated lights, except for those [above](#why).
- **What the 0.6 seconds are made of.** In [the benchmark](../../Benchmarks.md), that is how long
  Home Assistant's call took to return, with five bulbs that were told something all the time. A
  single call takes 0.12. This would fit if the calls were carried out one after another. Then the
  five bulbs can take 7.5 commands a second and not ten, and at half a second per spot, they skip
  about one tick in four or five and are two seconds behind. In the benchmark, every command had a
  colour and a brightness, though, and those of Runner Wave have nothing but a colour. A look at
  "Fades on time" and `ticks_skipped` will tell.
- **What a bulb does with its brightness while it is off.** It is told a colour and a brightness
  when it gets light again. Where it begins its fade is up to its maker.
- **Whether one can see the two steps into the dark**, the fade and the switching off.
