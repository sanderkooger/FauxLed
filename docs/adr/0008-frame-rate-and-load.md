# ADR 0008: the frame rate, and what a strip costs

Date: 25 December 2026 · Status: accepted · Scope: Phase 4, the integration

*Amended on 28 December 2026:* The numbers below are for Rainbow, one of WLED's effects, which are
removed ([ADR 0024](0024-the-legacy-family-is-removed.md)). `bench_load.py` lets Solid fade from
colour to colour now. There are no numbers for that yet.

*Amended on 31 December 2026:* A light that can fade by itself needs no frames any more, unless a
fade takes longer than ten seconds
([ADR 0003](0003-driving-real-lights.md#plain-light-needs-no-frames)). So the numbers below are for
such long fades, and for lights that cannot fade. `bench_load.py` lets Solid fade for 20 seconds, so
that it still measures the most that a strip can cost. Nobody has measured what a shorter change
costs now. It is one or two commands for each light, where it was ten a second.

## Decision

1. **The default stays at ten frames a second.** Eight lights then take 4.8 % of a processor core,
   the work of Home Assistant included. The budget is less than 5 % (K5). So it is met, but with
   little to spare.
2. **Every strip has a slider for its frame rate**, from 1 to 10. Half the frames cost half as much.
   A change applies from the next frame on, makes nothing jump, and outlives a restart. *(The upper
   end is 60 since [ADR 0012](0012-frame-rate-slider-up-to-sixty.md); the default stays ten.)*
3. **The lights and their commands belong out of the recorder.** With both in it, a strip costs
   nearly twice as much, and the database grows by 2 GB a day. The guide says how to leave them out.

This settles what [ADR 0003](0003-driving-real-lights.md#left-open) left open about the load. Codes
such as K5 refer to [requirements.md](../requirements.md).

## What it costs

Processor time of the whole of Home Assistant, as a share of one core, while eight lights show
Rainbow. Each number is the median of three runs:

| | Frames a second | Share of a core | Rows stored a second | Database, a day |
|---|---|---|---|---|
| The strip is off | | 0.02 % | | |
| The same commands without FauxLed | 10 | 3.6 % | | |
| **Without the recorder** | **10** | **4.8 %** | | |
| | 5 | 2.4 % | | |
| | 2 | 0.9 % | | |
| | 1 | 0.5 % | | |
| **Recorder without the lights and their commands**, as in the guide | **10** | **4.8 %** | 0 | 0 |
| | 5 | 2.6 % | 0 | 0 |
| | 2 | 1.0 % | 0 | 0 |
| | 1 | 0.5 % | 0 | 0 |
| Recorder without the lights | 10 | 5.8 % | 80 | 1.0 GB |
| Recorder with everything | 10 | 8.7 % | 161 | 2.3 GB |
| | 5 | 4.8 % | 80 | 1.1 GB |
| | 2 | 2.3 % | 32 | 0.6 GB |
| | 1 | 1.4 % | 16 | 0.3 GB |

The three runs without the recorder at ten frames a second took 4.70 to 4.84 %, and those with it as
in the guide 4.74 to 4.94 %. So the budget is met, but there is not much left of it.

- **Three quarters of it are Home Assistant's.** It takes 3.6 % to carry out 80 commands a second,
  whoever sends them. FauxLed adds 1.2 points, for drawing, keeping time, sending and listening to
  the answers.
- **What counts is the number of commands**, which is lights times frames. The more of them there
  are at once, the less each one costs. Without the recorder:

| Lights | 1 | 4 | 8 | 16 | 32 |
|---|---|---|---|---|---|
| Ten frames a second | 1.4 % | 2.7 % | 4.8 % | 7.5 % | 13.0 % |
| Five | | | 2.4 % | 4.1 % | 6.7 % |
| Two | | | 0.9 % | 1.6 % | 2.9 % |

- **Leaving out the lights is not enough.** Home Assistant also stores an event for every command.
  That was half of all rows, and ADR 0003 and the guide had missed it. Without these events, the
  logbook no longer says which action changed something. So the guide names that price.

### What got cheaper

Without the following, the budget would have been missed. The code before took 5.2 % (5.12–5.35),
and now it is 4.8 % (4.77–4.93), in eight runs of each side by side. Three things that happened for
every command do not any more:

- **White lights.** The nearest white was searched for by computing the curve of all whites again
  and again. Now the curve is computed once, and looking up a colour takes 10 µs instead of 70.
- **Abilities.** A light reports a new state after every command. FauxLed worked out from each what
  the light can do. Now it does so only if one of the attributes that say it has changed.
- **Time limits.** A command may take ten seconds. Each had a timer for that, which alone cost 0.17
  points. Now the frame loop looks at the clock, since it asks every light at every frame anyway
  whether it is ready. Who waits for a last command, such as switching off, still uses a timer.

ADR 0003 had measured 5.3–5.5 %, probably with [a slower package](#how-it-was-measured).

## The slider

- **One for each strip.** A strip on a slow radio network may need fewer frames than one on Wi-Fi.
- **Nothing jumps.** What a frame shows depends on the time alone (R5), and the transition of each
  command lasts until the next one, whenever that is (S2).
- **It is stored with the lights and their calibration**, in the options of the config entry. The
  form for these does not show it: one place is enough, and automations can use a slider.
- **No more than ten.** It would go past the budget, and a light that needs 50 ms to answer has
  little time left as it is.
- **No less than one.** The strip obeys its controls with the next frame, so at one frame a second
  that is up to a second late.

**Why not a lower default.** It would meet the budget with more room. But the budget is for ten
frames, and fewer of them can be seen.

### What a lower rate does to the picture

A light fades from one frame to the next, and misses what happens in between. We simulated that for
every effect, with its default settings on eight lights, and compared it with the effect itself. An
effect "looks right" here if its lights are visibly off for less than a twentieth of the time.
"Visibly" is 0.1 in Oklab, where black and white are 1 apart. Both limits are our choice.

| Frames a second | 10 | 5 | 2 | 1 |
|---|---|---|---|---|
| Effects that look right, of 135 | 118 | 93 | 43 | 22 |

- **Calm effects** need few frames. Aurora, Color Clouds, Pacifica, Sunrise and Solid look right
  even at one.
- **What flashes or runs suffers first**: Morse Code, Strobe Mega, Heartbeat, PacMan and Chase
  Flash. Flashes then fall between two frames.
- **Fewer frames flash less.** A light can go up or down once in a frame. So at six frames a second
  or fewer, none flashes more than three times a second, which is the limit of
  [ADR 0003](0003-driving-real-lights.md#flashing). We also simulated all effects at the highest
  speeds: at ten frames, 83 pass the limit, and at six, five or two, none does.

## When to lower it

1. **The server cannot keep up.** The sensor "Tick rate" then stays below the frame rate, or Home
   Assistant reacts late while a strip is on.
2. **The strips are long, or many.** 16 lights at five frames a second cost less than eight at ten.
3. **The radio network cannot keep up.** FauxLed notices a light that answers slowly, and sends it
   fewer commands. It does not notice that another device in the same Zigbee or Z-Wave network has
   to wait.

In all other cases, ten is right.

## Not built

- **No commands on a straight line.** While a colour changes evenly, one command with a long
  transition could take the place of many. That would save the most, above all in calm effects. But
  a light would then be on its own for seconds, and what it does when a new command comes in the
  middle of a transition is up to its maker. That needs real bulbs to try (Q4). *Added on 26
  December 2026:* [native effects](0013-fades-next-to-frames.md) consist of such lines. WLED's still
  get every frame.

## How it was measured

With `tools/bench_load.py`. Each run starts a Home Assistant 2026.12.3 of its own, on Python 3.14.4,
with the zip of a release and fake lamps of six kinds that take 40 to 60 ms to answer. It counts the
processor time of the whole process for 20 seconds. The machine is virtual, with 16 cores of a Xeon
E5-2673 v3 at 2.4 GHz. Four runs went on at the same time. We kept them only if all programs on the
machine together used less than 0.9 of its 16 cores, and repeated the others: next to a busy
program, the same strip seemed to cost up to 30 % more. The tool warns if there was one.

Three things would have spoiled the numbers:

- **SQLite's log** grows fast at first, and then no more. With it, the same strip seemed to fill
  4.8 GB a day instead of 2.3. That is probably why ADR 0003 says 6 GB.
- **What Home Assistant stores when it starts.** The recorder writes every five seconds, so some of
  that came later. Now the tool lets it write everything before it counts.
- **IDs.** Home Assistant makes one for every command, with the package `ulid_transform`. Version
  2.2.9 for Linux on x86-64 with glibc 2.41 or newer comes without its compiled part. All its other
  builds have it, also the one for Home Assistant's own container. So we used a build that has it.
  Without it, 80 commands a second cost about 0.15 points more, and the tool says so if it is
  missing.

## Left open

- **Small servers.** Nothing was measured on one, such as a Raspberry Pi. Its cores are slower, so
  the shares are higher.
- **Real bulbs and networks** (Q4, T2, T4). How many commands a mesh can carry is unknown.
- **The margin** is small. If a later Home Assistant needs more for a command, K5 is missed at ten
  frames a second. The tool will tell.
