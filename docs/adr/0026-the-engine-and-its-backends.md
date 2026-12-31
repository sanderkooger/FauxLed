# ADR 0026: the engine and its backends

Date: 28 December 2026 · Status: accepted · Scope: `driver.py`, `engine.py` and `planner.py` in
`src/fauxled/`, and `fixture.py`, `adapters.py` and `runtime.py` in the integration

*Amended later on 28 December 2026:* [ADR 0027](0027-the-pace-you-set.md) has changed the contract.
A light gets its command when a tick begins, whether or not it has answered the last one, and it can
be told to go dark. So the record no longer says whether a light reports, and `airtime` makes no
tick longer. The text below says how it is since then.

## Decision

1. **There are three layers.** An effect says what a light has to show at the end of a tick. The
   engine decides which light is told what, and when. A backend gets it there.
2. **Effects only ask the engine.** They know no brand, no protocol and nothing of Home Assistant,
   and they cannot reach any of it.
3. **The boundary is one file**, [`driver.py`](../../src/fauxled/driver.py). It has the interface
   that a backend implements for each light, and the contract of both sides in words.
4. **What a light can do is a capability record.** Nothing in it has a default, because every
   default would be a guess about some brand.
5. **Where a light can do less than an effect wants, the engine does the best it can.** The effect
   does not notice, and means the same.
6. **Another brand or another system is another backend.** No effect changes for it.
7. **Home Assistant is the first backend, and the only one so far.** Its numbers were measured on
   five KAJPLATS bulbs.

[ADR 0025](0025-the-tick-model.md) explains ticks. Codes such as S6 refer to
[requirements.md](../requirements.md).

## Why

Up to 0.6.0, everything that FauxLed knew of real lights was spread over its core. How long a fade
has to be, by how much two of them overlap and in which steps a transition is counted were constants
next to the effects, and they had been chosen for the bulbs of one maker behind one protocol. Hue
bulbs, a WLED strip or a bridge that wants to be spoken to directly would have needed changes in all
of that, and every effect would have had to be looked at again.

FauxLed is meant for more than one brand. So what differs between brands is on one side of a line
now, and what makes an effect is on the other one.

## The layers

```text
effect      look(course, lamp, tick)                    natives/
                 │  a colour, a brightness or None
                 ▼
engine      Strip, Planner, Engine                      engine.py, planner.py
                 │  Command             ▲  Lamp, with its Abilities
═════════════════╪══════════════════════╪═══════════    driver.py
                 ▼                      │
backend     Driver: lamp(), translate(), send()         fixture.py, adapters.py in the integration
                 │  light.turn_on, _off ▲  answers, errors, states
                 ▼                      │
            Home Assistant ─► Matter ─► the bulb
```

- **`Lamp`** is what a driver says of its light at a moment: what it can do, whether it can be told
  something, whether anybody knows what it shows, and how long it takes to answer.
- **`Command`** is what the engine wants of it: a colour at full value, a brightness and a
  transition. Whatever is None stays as it is, and must not be sent. That is how a wave of colours
  leaves the brightness alone all the way down to the bulb.
- **`Engine`** does a round whenever a light needs something: it asks all drivers, plans, has them
  translate their commands and sends these. The three steps can be done one by one, because Home
  Assistant wants the first and the last one in its event loop, and the computing somewhere else
  (K7).

## The capability record

| `Abilities` | What it says | A KAJPLATS bulb in Home Assistant |
|---|---|---|
| `modes` | Whether the light has colours, white of a temperature, or plain white | Colours, and white of a temperature |
| `fading` | In which steps a transition is counted, and which is the shortest and the longest that the light keeps to. None if it cannot fade | Steps of 0.1 seconds, from 0.3 to 10 |
| `levels` | How many steps of brightness there are | 255 |
| `airtime` | For how many seconds a command keeps the network that all lights share. It only decides in how many steps a light goes that cannot fade | 0.1 |

**Where the numbers come from.** Transitions from 0.3 to 10 seconds were sent to the five bulbs, and
they kept to them. Steps of 60 degrees looked right. The bulbs have carried 7.5 commands a second in
[the benchmark](../../Benchmarks.md), and each of these had a colour and a brightness, for which
Home Assistant sends a Matter bulb two. So `airtime` is a little less than what one of them took.
Nobody has measured where the limit is. The time to answer is measured all the time, for every
light, and is not a part of the record.

The integration gives these numbers to all lights that Home Assistant has, as nobody has measured
others yet. What it can find out, it does: the modes, and whether a light can fade at all.

## What the engine makes of it

| If a light… | it gets… |
|---|---|
| cannot fade for as long as a tick lasts | several fades, one after the other. In a tick of 25 seconds, these are three of 8.3 for the bulbs above. |
| only fades for whole seconds | the longest transition that fits: one second in a tick of 1.9 |
| cannot fade at all | steps that are evenly spread over the transition: as many as it can follow and the network has room for, but never more than ten a second |
| has few steps of brightness | the nearest one, and none of them only if the effect wants it dark |
| has to go dark | its faintest light first, if it can fade, and with the next tick it is switched off ([ADR 0027](0027-the-pace-you-set.md#dark)) |
| answers slowly, or never says that it has taken a command | its commands with the ticks, like all others. Only one that has left three of them unanswered gets none until it answers. |
| makes white and colours in two ways | a jump between the two (S4) |
| cannot show a colour | whatever comes closest. That is for the backend, which knows its lights. |

At the end of a tick, every light shows what the effect wants, whatever it can do. Lights of several
kinds can share a strip.

## The contract

It is written in [`driver.py`](../../src/fauxled/driver.py), next to the code. In short:

- **The engine** gives a light its command when the tick begins, whether or not it has answered the
  one before, and never queues one. It leaves out a light that is not free, and does not make up for
  what that has missed. It only asks for transitions that the light can do and that are over when
  its next command comes. It says what has changed, and nothing else. A light goes dark with a level
  of 0, and gets a colour and a level when it is to give light again.
- **A driver** never waits and never fails: what has become of a command shows in the next `lamp()`.
  It takes a command while others are still under way, and keeps them in their order. How many that
  can be is for the driver to say. A light with too many of them is not free until it has answered
  one. It sends nothing that nobody has asked for. It wakes up whoever runs the engine when its
  light is free again, has refused a command, has come back or has gone. *(Added on 31 December
  2026:)* A light that is off comes on first, by itself, and then gets its colour and its level one
  after the other. All of that is over when the command would have been, and
  [ADR 0003](0003-driving-real-lights.md#on-first) has the reasons.

## Adding a backend

1. **Measure the lights**: which transitions they keep to, and how many commands they and their
   network take. Write down where each number comes from.
2. **Write a `Driver`**: `lamp()` with the record, `translate()` for the words of the system, and
   `send()`. The messages can be anything. The engine only hands them on.
3. **Run an `Engine`** with one driver for each light, in the order of the strip. `drive()` does a
   round, and returns after how many seconds it wants to be called again. Call it earlier if a light
   is free again or something was changed.
4. **Test it** like the ones in [`tests/backends.py`](../../tests/backends.py): a bulb like ours, a
   lamp that cannot fade, a slow one that only counts in whole seconds, and a wire whose messages
   are bytes. `tests/test_ticks.py` and `tests/test_driver.py` play all effects on them. Not a line
   of an effect or of the engine is different for any of them.

`tests/test_driver.py` also makes sure that no effect can import the engine or a driver, and that no
brand is named on their side of the boundary.

## What else we thought of

- **Effects that send commands themselves**, with a helper for every brand. Then each effect has to
  be right for each brand, and a new brand is a change of all of them.
- **Telling an effect what the lights can do.** It would be used sooner or later, and the same
  effect would be another one on other bulbs. A course only says how many lights there are.
- **One driver for a whole strip.** Lights of several makers could not share a strip then, and every
  backend would have to keep the pace of each light by itself (K2).
- **Drivers with `async` methods.** The core would need an event loop, and so would its tests and
  the previews. A driver that only sets something on its way needs none.

## Left open

- **There is no second backend for real lights.** The others are in the tests. The first real one
  will show what the record lacks.
- **Solid is not driven by the engine.** It is made of frames
  ([ADR 0013](0013-fades-next-to-frames.md)), and the loop of the integration still times them. They
  go through the same adapters and the same `send()`, so the way to the lights is one. But a new
  backend has to do that part by itself until Solid is made of ticks, too. *Amended on 31 December
  2026:* a light that can fade
  [needs no frames](0003-driving-real-lights.md#plain-light-needs-no-frames) of Solid any more.
  `Strip.aim` says where it has to get, and `Fixture.change()` tells it so, one thing after the
  other.
- **A strip on two networks** counts as if all of its lights shared one. Its lights that cannot fade
  go in fewer steps than they could then.
- **A system that takes all lights at once** gets its messages one by one. If it needs to know when
  a round is over, the interface needs one more method.
