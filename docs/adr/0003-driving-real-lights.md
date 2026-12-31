# ADR 0003: driving real lights

Date: 24 December 2026 · Status: accepted · Scope: Phase 2, `custom_components/fauxled`

*Amended on 28 December 2026:* The effects that flash were WLED's, and
[ADR 0024](0024-the-legacy-family-is-removed.md) has removed them. How lights are driven is as it
was. The adapters are a part of the first backend now, behind the boundary of
[ADR 0026](0026-the-engine-and-its-backends.md). While a native effect is on, a light can have
several commands under way, and gets the next one without having answered the last
([ADR 0027](0027-the-pace-you-set.md)).

*Amended on 30 December 2026:* A light that joins in gets its colour first, and then fades to its
brightness. The reason is that not every light can fade
[both at once](#a-colour-and-a-brightness-at-once).

## Decision

1. **Colour and darkness are sent separately.** A light is told its colour at full strength, and how
   dark it is goes into its brightness. Each of the two is sent only when it changes.
2. **Every light has its own pace.** It gets one command at a time. What it has no time for is
   dropped.
3. **The event loop keeps time and sends; a thread computes**, one for each strip.
4. **White lights show whites as whites, and colours by their lightness.**
5. **Effects that flash get a warning, not a limit.**

This settles what [ADR 0001](0001-engine-design-and-language.md#left-open) left for Phase 2. Codes
such as S5 refer to [requirements.md](../requirements.md).

## Darkness

S5 says that a frame carries colour only, so that it never overwrites the user's brightness. Blink,
Wipe and Fireworks need lights that go dark. There are two ways to ask for a dark red:

| Command | What speaks against it |
|---|---|
| `rgb_color: [64, 0, 0]` | Not every integration takes it literally. In Home Assistant 2026.12.3, Kuler Sky and some KNX lights multiply it by a brightness, and Z-Wave.Me turns black into white. The modes `xy` and `hs` cannot say it at all. |
| `rgb_color: [255, 0, 0]` and `brightness: 64` | A frame changes the brightness of a light. |

FauxLed does the second. The brightness that belongs to the user is the one of the strip, and no
frame touches it. The brightness of a light is that level, times the level of its pixel, times its
calibration. An effect that changes only colours still sends only colours. Black is `turn_off`.

## Colour modes

A light is driven in the first of these modes that it supports:

| Mode | How it gets its colour |
|---|---|
| `rgbww` | Home Assistant's conversion, with the light's own range of whites |
| `rgbw` | the white LED takes over the white that is in the colour |
| `rgb`, `xy`, `hs` | converted by the core; `xy` comes before `hs` because it says exactly which colour is meant |
| `color_temp` | see below |
| `brightness` | the level that a white light would get |

A light that can only be switched on and off cannot be a pixel, and the config flow refuses it.

*Added in Phase 4:* this is for the colours of an effect. Plain white light, Solid in a white that
was chosen by its temperature, is shown with the light's own whites
([ADR 0010](0010-colour-temperature.md)).

**A white light** looks for the nearest white it can show and measures how far away that is, in
Oklab. Up to 0.04 the colour is a shade of white: it keeps its temperature and its level. From 0.2
on it is a colour, of which only the lightness is shown, in the middle of the light's range. In
between the two are mixed, so a smooth change stays smooth. The limits are our choice: WLED's orange
is 0.03 away, pink 0.08, yellow 0.16 and green 0.35.

A colour that a white light cannot show is reported once for each light in the log, and also in the
diagnostics and the self-test (C3). For a colour light, Home Assistant does not tell which colours
it can show, so FauxLed cannot tell either.

## The pace of a light

- **Ten frames a second**, each with a transition that lasts until the next command (S2). For a
  light that takes 250 ms to answer that is 300 ms, and it gets every third frame. *Added in Phase
  4:* each strip has a slider for [fewer frames](0008-frame-rate-and-load.md).
- **Busy until it answers** (S6). Hue, ZHA, Matter, Z-Wave JS and WiZ, for example, wait for the
  answer to a request. ESPHome and MQTT only hand it over. So a command that returns within 10 ms
  counts as answered once the light reports a state, or is given up on after a second. *Added in
  Phase 4:* that is the delivery mode Readback, the default. In
  [Send only](0011-readback-or-send-only.md), a light is free as soon as the command returns.
- **Trouble with one light does not reach the others** (S8). After an error, FauxLed tries again at
  the next frame, then after pauses that grow from 1 to 30 seconds. A command may take 10 seconds. A
  light that is unavailable gets no commands. *Amended on 31 December 2026:* that goes on after the
  strip is switched off. An off that a light refused is tried again, and a light that was away is
  told when it returns, until it has heard it or the strip is switched on again.
- **Joining in** takes 0.75 seconds, WLED's default for a transition. The light is told everything,
  since nobody knows what it shows (S1). *Amended on 30 December 2026:* it is told that
  [in two steps](#a-colour-and-a-brightness-at-once).

*Added on 26 December 2026:* all this is about frames.
[Native effects](0013-fades-next-to-frames.md) give a light fades that last for seconds, and
[ADR 0015](0015-when-a-light-gets-its-next-fade.md) says when.

## A colour and a brightness at once

*Added on 30 December 2026.* Sometimes, "Warm white lights do not come up all the same colour",
Sander wrote of a strip of five KAJPLATS bulbs, which are two models. Up to version 0.10.0, plain
light was switched on with one command: `color_temp_kelvin: 2000`, `brightness: 38` and
`transition: 0.75`. For a bulb with Matter, Home Assistant makes two commands of it, and so there
are two fades at the same time.

We simulated five such bulbs, which went off in the middle of Runner Wave and then came on in white:

| Bulbs that… | came on | and after the 0.75 seconds |
|---|---|---|
| carry out both fades | in the five colours that the effect had left | were white |
| can only fade one thing at a time | in the same five colours | **still had these five colours** |

All of them reported 2000 K, because a bulb reports what it was told. Both delivery modes gave the
same. The second kind also went wrong while the strip was on. A change from Runner Wave to 2000 K
left five whites that were nearly the same, and a transition of 0.1 seconds was enough for that.

**There are such bulbs.** Of IKEA's Zigbee lights,
[Zigbee2MQTT says](https://www.zigbee2mqtt.io/devices/KAJPLATS_CWS.html) that they "only support
transitions on 1 attribute at a time". If a temperature and a brightness come in one command, the
transition of the temperature "is ignored". ZHA has
[a setting](https://github.com/zigpy/zha/blob/dev/zha/application/platforms/light/__init__.py) that
switches a light on at a low brightness and gives it its colour first. Whether the five bulbs with
Matter are of this kind too has not been measured.

So plain light asks for both at once only where nothing can remain of it:

- **A light that joins in gets its colour first**, without a transition. As soon as that is done, it
  fades to its brightness in 0.75 seconds. If it is off, it comes on at a brightness of 1 for that,
  so that nobody sees the colour that it had. If it is on, it is not dimmed.
- **Between two frames, both can change together.** When nothing changes any more, the light gets
  its colour once more, by itself.
- **From a colour to a white, or back, there is no transition** (S4), and nor is there one in the
  first frame after an effect. Before, that took as long as a frame.
- **A light that cannot fade, or has no colour**, gets one command, as before.

| Instead | Why not |
|---|---|
| The colour and the brightness in turns, from frame to frame | Every fade from one colour to another would have half as many steps. |
| The second step with the next frame | An effect can begin in between, and would find its lights at their faintest. At one frame a second, they would also be faint for that long. |
| A ramp of frames for everything that joins in | That is up to eight commands instead of two, and a dip for every light that is on. |
| Looking at what the lights report, and telling them again | They report the right colour while they show the wrong one. And it would undo [what somebody has set by hand](0023-per-bulb-control.md#who-has-the-last-word). |

`tests/ha/test_warm_white.py` has these bulbs, and asks which colours somebody would see in the
room. The self-test and [the benchmark](../../Benchmarks.md) change nothing but the colour, so their
numbers are what they were.

## Threads and time

A `Strip` belongs to one worker thread (K7). For each frame, the event loop notes which lights are
free, has the thread draw the frame and turn it into commands, and sends them. If a frame is late,
the next one is not hurried: the engine adds up time, not frames.

After a restart, the animation goes on once Home Assistant has started, not earlier. Home Assistant
waits at the end of its start until no command is under way, and a running animation always has
some.

## The strip as a light

- It offers RGB if at least one of its lights shows colour, else a colour temperature, else only
  brightness. RGB is what WLED's colour selectors hold, so no conversion changes what the user
  chose. *Changed in Phase 4:* it offers [both](0010-colour-temperature.md) if its lights have both.
- While the first colour has no influence on what is shown, as in Rainbow, the strip reports the
  mode `brightness` and no colour.
- Choosing the effect that is already running changes nothing, because a scene does so every time.
  *Added in Phase 3:* if the strip was off, the effect begins again, with the settings that it had.
  Otherwise the sun of Sunrise would rise on the first morning only.
- FauxLed's services change what the strip shows. They never switch it on or off.

## What it costs

Measured on the machine of ADR 0001, in Home Assistant 2026.12.3 with the built `fauxled.zip`. Eight
fake lamps of six kinds took 40–60 ms to answer. Rainbow at ten frames a second makes 80 commands a
second. Processor time over 20 seconds, for all of Home Assistant.

*Added in Phase 4:* these numbers are out of date. A strip costs less now, and the database grows
more slowly than it says here: [ADR 0008](0008-frame-rate-and-load.md#what-it-costs).

| | Share of a core |
|---|---|
| Strip off | 0.4 % or less |
| Solid, which sends nothing once it is shown | 0.8–0.9 % |
| The same number of commands without FauxLed | 4.0–4.1 % |
| **Rainbow, without the recorder** | **5.3–5.5 %** |
| Rainbow, recorder on, lamps excluded | 6.9 % |
| Rainbow, recorder on | 9.0–9.8 % |

- **The budget of 5 % (K5) is just missed.** FauxLed takes about 1.4 %. Of that, 0.4 % is for
  drawing the frames and turning them into commands, and the rest for keeping time and sending. Home
  Assistant takes the other 4 % to carry out the commands.
- ADR 0001 expected 2.5 % together. Its fake lights answered at once, and its script did nothing but
  send.
- **The recorder is the bigger problem.** It stored 89 rows a second, which is about 6 GB a day. The
  guide says how to [leave the lights out](../guide.md#keep-the-lights-out-of-the-history).

## Flashing

At its default speed, Blink flashes every 2.6 seconds. At full speed it reaches 1.5 flashes a
second, and with the master speed at 2 as well the three flashes a second at which accessibility
guidelines (WCAG 2.3.1) draw the line. Fireworks lights up single lights at random.

A limit would have to know how often every effect flashes at every setting, and would take away
values that WLED has. So the service descriptions, the README and the guide warn instead.

*Added in Phase 3:* Strobe, Lightning, Heartbeat and others flash too. Tests with up to eight lights
make sure that at its default speed no effect passes three flashes a second, on one light or on the
whole strip, at its lowest, usual and highest intensity, with its default palette or a plain colour,
and in the self-test. Another one tries a dark colour on a light strip of twelve. To pass them, some
effects are slower or calmer than in WLED: Chase Flash, Fairy, Fill Noise, Noise 1 to Noise 4, Bpm,
Colortwinkles, Fire 2012, Meteor with five meteors or more, Phased Noise, Chunchun, PacMan, Bouncing
Balls, Popcorn, Sinelon Rainbow, and the waves of brightness in Pride 2015 and Colorwaves. In the
particle systems,
[fewer things happen at a time](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/parity.md#the-particle-systems).

Random lights need more than that. If each of a few bulbs lit up when it liked, four would do so
within a second again and again: in a simulation of Colortwinkles and Twinklecat, up to once a
minute at the default intensity and eight times a minute at the highest. So they follow a timetable
that leaves room for one bulb of a group in each half of a second, and a short strip is one group.

A strip can still pass the limit in six ways, and the guide warns of each:

- **More speed.** 69 of the 135 effects need no master speed for that. Bpm needs only a speed of
  about 80, Chase 2 and Chase Flash one of about 130, Bouncing Balls, Phased and Phased Noise one of
  about 140, and Twinklecat one of about 150, at its highest intensity. Candle and Candle Multi
  preset 96, and pass the limit from about 105. PacMan is at the limit with the speed that it
  presets, 192. Of the particle systems, PS Fire 1D passes it from about 150, PS DripDrop at its
  highest intensity from about 170, PS Chase and PS Dancing Shadows from about 180, PS Pinball from
  about 190 and PS 1D Balance from about 220. In the other five, the first slider does something
  else, and never leads past the limit.
- **A palette with many light and dark bands** that moves past the lights. We tried the 70 palettes
  from 3 to 72 with each effect at its default speed. Twenty-two effects pass the limit with some of
  them: Noise 2 with 17, Washing Machine with 11, Noise 3 with ten, Fire 2012 and PS Fire 1D with
  eight each, Noise 4 with seven, Glitter with five, Chase Rainbow, Rainbow, Rainbow Runner and
  Colorwaves with four each, Noise 1, Lake, PacMan and Plasma with three each, Flow and Noise Pal
  with two each, and Colorloop, Fill Noise, Flow Stripe, Railway and Sinelon Rainbow with Rainbow
  Bands only.
- **Many lights.** The longer the strip, the more sparks, balls and spotlights there are in
  Fireworks 1D, Rolling Balls and Dancing Shadows, and the more of them pass a light within a
  second. In white, at their default speed and intensity, Fireworks 1D passes the limit from 11
  lights on, Rolling Balls from 12 and Dancing Shadows from 16, once in three to five minutes. On 20
  lights, it is about 25 times a minute, ten times and less than once. In their default colours, it
  is about once in two minutes, twice a minute and never in nine minutes. We found that when we
  merged the last 14 effects and tried all 124 on 9, 10, 12, 20, 30 and 50 lights. On ten, the first
  two did not do it in an hour. Of the particle systems, PS Pinball does it from 14 lights on and PS
  Dancing Shadows from 16, once in three to ten minutes. On 20, 30 and 50 lights, that is this many
  times a minute, in white at the default settings:

  | Lights | 20 | 30 | 50 |
  |---|---|---|---|
  | PS Dancing Shadows | 5 | 91 | 365 |
  | PS Fireworks 1D | – | 1.3 | 39 |
  | PS Pinball, PS Fire 1D, PS 1D Balance | 0.3 or less | 0.3 | about 1 |
- **Chance.** In Rain at its highest intensity, four drops pass one of eight lights within a second
  about once in two minutes. At its default intensity we saw that twice in five hours. We never saw
  it in twelve random effects of
  [the fifth batch](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/parity.md#the-fifth-batch)
  and the seven of
  [the last 14](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/parity.md#the-last-14),
  which we simulated for two hours or more each, on one to eight lights. On 20 and on 30 lights,
  Glitter did it twice in two hours at its highest intensity. Apart from the three above, no other
  random effect did it on 20 lights within 20 minutes. We ran the particle systems for an hour each,
  on two, four, six, eight and ten lights in white. Only two did it, on eight lights, once or twice:
  PS Pinball at its default intensity, and PS Spray 1D at its highest.
- **Pixels in step.** In Saw at an intensity of 64, and in Two Dots on six lights at 255, all edges
  pass from one bulb to the next at the same moment. In white or yellow, the light of the whole
  strip then goes up and down by an eighth of white or a little more, three to four times a second.
  We found that when we tried all 124 effects at 17 intensities on four, six and eight lights. No
  other one does it.
- **Two light colours and a dark one.** *Added in Phase 4*, when the second and the third colour got
  a service. We tried black, dark grey, white and WLED's orange in every combination, on one to ten
  lights at the default settings. Only Oscillate passes the limit, with up to four flashes a second.
  Custom sliders and checkboxes never led past it.

*Added in Phase 4:* at six frames a second or fewer, no light can pass it
([ADR 0008](0008-frame-rate-and-load.md#what-a-lower-rate-does-to-the-picture)).

## Left open

- **Real bulbs.** Nothing in this document has been tried on real ones (Q4, T2, T4). Mesh networks
  such as Zigbee may not carry 80 commands a second. *Added in Phase 4:*
  [Benchmarks.md](../../Benchmarks.md) collects how many commands real bulbs answer.
- **The load.** It grows with the number of commands, so a lower frame rate would help slow servers.
  *Settled in Phase 4:* [ADR 0008](0008-frame-rate-and-load.md).
- **Z-Wave.Me** ignores the brightness in a command that also has a colour. Its lights will be too
  bright whenever both change.
- **Long strips.** Fireworks 1D, Rolling Balls, Dancing Shadows and some of the particle systems can
  flash too often on more than ten lights. With fewer sparks, balls and spotlights there, they would
  stay below the limit.
- **Lights that several hands control.** FauxLed does not notice if somebody else changes a light
  while the strip is on. *Since 30 December 2026*, whoever chooses the colour of the strip
  [once more](0023-per-bulb-control.md#the-same-once-more) reaches such a light as well.
- **Both at once in an effect.** *Added on 30 December 2026.* The effects that are made of light
  tell a light its colour and its brightness in one command, with one transition for the whole tick.
  A bulb that can only fade one of the two will show other colours there. That needs a look at real
  bulbs first, and then [an ability](0026-the-engine-and-its-backends.md#adding-a-backend) for it.
