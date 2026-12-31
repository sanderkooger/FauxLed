# Architecture

How FauxLed is built. The reasons and the measurements are in twenty-seven decision records:
[ADR 0001](adr/0001-engine-design-and-language.md) about the engine,
[ADR 0002](adr/0002-shipping-the-core.md) about packaging,
[ADR 0003](adr/0003-driving-real-lights.md) about driving lights,
[ADR 0004](adr/0004-what-an-effect-knows-of-the-past.md) about what an effect knows of the past,
[ADR 0005](adr/0005-particles-and-their-memory.md) about particles and their memory,
[ADR 0006](adr/0006-wleds-controls-in-home-assistant.md) about WLED's controls in Home Assistant,
[ADR 0007](adr/0007-playlists.md) about playlists, [ADR 0008](adr/0008-frame-rate-and-load.md) about
the frame rate and what a strip costs, [ADR 0009](adr/0009-releases-from-commit-messages.md) about
releases, [ADR 0010](adr/0010-colour-temperature.md) about colour temperature and the order of the
effects, [ADR 0011](adr/0011-readback-or-send-only.md) about waiting for the lights, or not,
[ADR 0012](adr/0012-frame-rate-slider-up-to-sixty.md) about the frame rate slider going up to sixty,
[ADR 0013](adr/0013-fades-next-to-frames.md) about native effects, which are fades and not frames,
[ADR 0014](adr/0014-knots-and-seconds-per-spot.md) about what these are made of, and their pace,
[ADR 0015](adr/0015-when-a-light-gets-its-next-fade.md) about when a light gets its next fade,
[ADR 0016](adr/0016-which-way-a-colour-takes.md) about which way a colour takes in between,
[ADR 0017](adr/0017-the-palette-compiler.md) about how a palette becomes a few knots,
[ADR 0018](adr/0018-the-native-catalogue.md) about all native effects, and what they cost,
[ADR 0019](adr/0019-aurora-as-fades.md) about northern lights that are made of fades,
[ADR 0020](adr/0020-the-legacy-prefix.md) about the names of effects, and old ones that stay valid,
[ADR 0021](adr/0021-a-card-without-dependencies.md) about the card for dashboards,
[ADR 0022](adr/0022-a-card-like-home-assistants-own.md) about how it looks and works,
[ADR 0023](adr/0023-per-bulb-control.md) about each bulb by itself,
[ADR 0024](adr/0024-the-legacy-family-is-removed.md) about the removal of WLED's effects,
[ADR 0025](adr/0025-the-tick-model.md) about the ticks that native effects are made of now,
[ADR 0026](adr/0026-the-engine-and-its-backends.md) about the engine and its backends, and
[ADR 0027](adr/0027-the-pace-you-set.md) about the pace of the ticks, and lights that go dark. Some
of the older ones are about what has been removed or replaced since: 0004, 0005, 0014, 0015, 0017
and 0020, and parts of others. They say so. Codes such as R2 refer to
[requirements.md](requirements.md), the specification.

## Two packages, one direction

```text
Home Assistant
  custom_components/fauxled     config flow, light entity, services, loop of a strip, diagnostics
        │  imports
        ▼
  fauxled                       effects, palettes, colour, engine; no Home Assistant imports
```

The core never imports `homeassistant` and needs only the standard library. That keeps effects
testable without Home Assistant and lets the CLI draw them. A release packs both into one zip, with
the core inside the integration. In a checkout, the integration uses the installed core.

**The core**, in `src/fauxled/`:

| Part | Location | Status |
|---|---|---|
| Manifest of the palettes, and its loader | `data/`, `manifest.py` | built |
| Colour types, conversions and blending | `color.py` | built |
| Palettes | `palette.py` | built |
| Seeded randomness | `rng.py` | built |
| What an effect made of frames is, and its settings | `effect.py` | built |
| The only one of these, plain light | `effects/solid.py` | built |
| Native effects: what one consists of, its ticks, and how long a fade takes | `native.py` | built |
| A palette as a few colours that are equally far apart | `ring.py` | built |
| The native effects, one file each | `natives/` | 6 |
| Which light is told what in which tick | `planner.py` | built |
| The boundary to the lights: what one can do, and the contract of a backend | `driver.py` | built |
| All effects in one list, in the order in which people see them (H2), and the names that they had before (N13) | `catalogue.py` | built |
| Playlists: which look is on at which moment (H3) | `playlist.py` | built |
| Strip: time, playlists, crossfades, skipped targets, saved state. Engine: a strip on the lights of its backends | `engine.py` | built |
| Lists and previews (D5) | `cli.py` | built |

**The integration**, in `custom_components/fauxled/`:

| Part | Location | Status |
|---|---|---|
| Finding the core, in a release or a checkout | `_core.py` | built |
| Loop of a strip, for frames and for ticks, its worker thread and its saved state | `runtime.py` | built |
| Pace, latency and failures of one light, in both delivery modes (S6–S8, K2). It is the driver of the light. | `fixture.py` | built |
| Fixture mapping: strip colour to what each light supports (C1–C5) | `adapters.py` | built, but see C5 below |
| The strip as a light (H2, S9) | `light.py` | built |
| Numbers, and the lists of palettes, directions and delivery modes (H2) | `number.py`, `select.py`, `entity.py` | built |
| Services (H3) and the self-test (H8) | `services.py`, `self_test.py` | built |
| Setting up and changing a strip (H1, H4) | `config_flow.py` | built |
| Sensors and the file for bug reports (H6) | `sensor.py`, `diagnostics.py` | built |
| The card for dashboards, and how a page gets it (H7) | `www/fauxled-card.js`, `card.py` | built |

CI runs the tests of both and of the card, hassfest and the HACS validation. If they pass on `main`,
the commit messages decide whether there is a release and which version it gets
([ADR 0009](adr/0009-releases-from-commit-messages.md)). [CHANGELOG.md](../CHANGELOG.md) says what
each one brings.

## The strip

Strip length equals fixture count (R2). Effect pixel `i` is fixture `i`, one colour each, in the
order the user chose. There is no virtual resolution and no reduction step; R2 replaces the older
wording in §0 and P4 of the requirements.

## One frame

Frames are for plain light, and for the way to it and back. `Strip.advance(elapsed_ms)` draws one,
without any I/O. The integration calls it with the time that passed on a monotonic clock:

1. **Playlist.** If one is being played, find out which entry is on by now. An entry begins at its
   own moment: the time before it still belongs to the old look, and the rest to the new one
   ([ADR 0007](adr/0007-playlists.md)).
2. **Effect.** Ask Solid for the colour of each pixel (R1). It is the first colour of the strip,
   which is a white of 2000 K on a new one
   ([ADR 0010](adr/0010-colour-temperature.md#what-a-new-strip-shows)).
3. **Crossfade.** After a change that shows, move part of the way from the colours shown now to the
   new ones, without passing through white (S4). Plain white light, Solid in a white that was chosen
   by its temperature, fades to another white on the scale of temperatures. If the lights have a
   mode of their own for it, the change between it and colours is a cut
   ([ADR 0010](adr/0010-colour-temperature.md)).
4. **Targets.** Return a `Frame` with a target for each fixture, marked as changed if it differs
   enough from what was last sent (S7). So plain light sends nothing until something changes. If
   the strip is plain white light, the frame has its temperature too, for the lights that can be
   told one.

`Strip.aim` says where a crossfade leads to, and how long it takes. That is all that a light needs
which can fade by itself. It is told so once, and no frames
([ADR 0003](adr/0003-driving-real-lights.md#plain-light-needs-no-frames)).

```text
Solid ─► strip colour ─► crossfade ─► target │ ─► fixture mapping ─► light service call
                        fauxled                          │        custom_components/fauxled
```

Colours are blended in Oklab (S3). A conversion that cannot hold a colour says so (C3).

## From a frame to the lights

`Runtime` does this for one strip, ten times a second or less often if the user wants that:

```text
event loop      Fixture.order: is the light free?                      Fixture.take: plan, send
                               │                                                    ▲
worker thread                  └─► Strip.advance ─► Adapter.message, if it is free ─┘
```

- **Threads.** The event loop only keeps time and sends. Everything that computes, and every change
  of the strip, happens in the one worker thread of the strip (K7), because a `Strip` has no locks.
- **Sending.** Each command has a transition that lasts until the next one, so the light moves
  smoothly between frames (S2). Lights are told one by one, not as a group (K2). A light never gets
  a second command while one is under way: frames are dropped, never queued (S6). `Strip.resend()`
  makes up for a dropped target, and brings a lost light up to date when it returns (S8).
- **One thing after the other.** `Fixture.change()` splits what a light has to be told into its
  colour and its brightness. One task for each light sends them, as `_steps`: the light has to be on
  first, and to answer each before it gets the next. What is newer replaces what has not been sent.
  So a light of which nobody knows what it shows gets its colour first, and then fades to its
  brightness ([ADR 0003](adr/0003-driving-real-lights.md#on-first)).
- **Did it do that?** The same task compares what the light reports with what it was told, a second
  after its fade is over, and tells it again. What an action of Home Assistant has done to the light
  itself is left alone. `Runtime` listens for these actions
  ([ADR 0003](adr/0003-driving-real-lights.md#what-a-light-says-that-it-shows)).
- **Off.** `Fixture.switch_off()` forgets everything that was planned, ends a fade that is under
  way, and sends the off. As long as the strip is off, `Fixture.stay_off()` tells every light again
  that is on for no reason ([ADR 0003](adr/0003-driving-real-lights.md#off-is-the-last-word)).
- **The same once more.** What somebody chooses for the strip is told to all of its lights, even if
  the strip has it already. `Fixture.remind()` sees to that
  ([ADR 0023](adr/0023-per-bulb-control.md#the-same-once-more)).
- **Delivery mode.** In Readback, a command is under way until the light has answered. In Send only,
  it is until Home Assistant's call returns, and nobody waits for the light. `Fixture` knows which,
  and counts what was accepted and what was answered separately
  ([ADR 0011](adr/0011-readback-or-send-only.md)).
- **Frame rate.** The loop looks it up for every frame. The transition of the commands and the time
  until the next frame both follow from it, and what is shown from the time alone. So a change of it
  makes nothing jump ([ADR 0008](adr/0008-frame-rate-and-load.md)).
- **State.** `Strip.snapshot()` goes into Home Assistant's memory for restored entities, and
  `Strip.restore()` lets the animation go on after a restart (S9). The lights, their calibration,
  the frame rate and the delivery mode are options of the config entry.
- **Entities.** The strip holds all values. After every change, and when a playlist goes on to its
  next entry, `Runtime` has the light, the sliders and the lists write their states.
- **Brightness.** The strip's own stays with the user's slider. Frames darken single lights through
  their brightness (S5).

## One tick

A native effect has no frames ([ADR 0013](adr/0013-fades-next-to-frames.md)). It is made of ticks.
In every tick, each light gets one command at most: a colour, a brightness or both, and a transition
that is over when the next tick begins ([ADR 0025](adr/0025-the-tick-model.md)). Three layers do
that, and each of them only knows the next one
([ADR 0026](adr/0026-the-engine-and-its-backends.md)):

```text
effect      look(course, lamp, tick) ─► colour, brightness or None
engine      Strip, Planner, Engine   ─► Command: colour, level, transition
            ═══════════════ driver.py: Driver, Abilities ═══════════════
backend     Fixture, Adapter         ─► light.turn_on, light.turn_off
```

This is one round of the engine. `Runtime` does it when a tick begins, when a light that was left
out is free again, and when something was changed:

```text
event loop      Engine.ask: how is every light doing?                  Engine.tell: send
                               │                                               ▲
worker thread                  └─► Strip.let_pass ─► Engine.plan ─► translate ─┘
```

1. **Time.** `Strip.let_pass(elapsed_ms)` moves the ticks on, and a playlist with them. The phase is
   how many have passed. So another pace changes how long a tick takes, and nothing else.
2. **Pace.** A tick is as long as the seconds per spot and the master speed say, and at least half a
   second. The lights and their answers have no say in that
   ([ADR 0027](adr/0027-the-pace-you-set.md)).
3. **Look.** It asks the effect what every light has to show at the end of the tick. That is a pure
   function of the light, the number of the tick and a `Course`, which holds all that stays the same
   until something is changed.
4. **Command.** What is new for the light becomes its command, in a transition that it can do. A
   light that cannot fade, or not for so long, gets several commands. One that has to be dark gets
   its faintest light, and is switched off with the next tick. One that was left out gets a shorter
   fade, or waits for the next tick. A light that has everything already gets none. If a light is
   off, `Fixture` makes three commands of the one: on, its colour, and its brightness. If the
   light is slower than the ticks, its brightness still comes right after the first colour, and an
   off comes after both.
5. **Sleep.** The plan also says after how many seconds the next light needs something. The loop
   sleeps until then, or until a light is free again or something was changed.

- **One loop.** `Runtime` goes from frames to ticks and back when the strip goes from Solid to a
  native effect or back, also in the middle of a playlist. Then every light is told everything.
- **Delivery mode.** While ticks are played, nobody waits for the lights, in either mode. `Fixture`
  still notes their answers, and leaves out a light that has not answered its last three commands.
- **Previews.** `Strip.advance()` works for native effects too. It shows what lights would do that
  are always in time and go round the colour circle from one colour to the next.

## The card

`www/fauxled-card.js` is the only part that runs in a browser. It is plain JavaScript without
dependencies, and is not built from anything
([ADR 0021](adr/0021-a-card-without-dependencies.md)):

```text
server     card.py: every page loads the file        the entities of the strip: states, actions
                         │                                       │                  ▲
browser                  └─► FauxledCard ◄── hass.states ────────┘                  │
                             the tile, the popup ─────────── hass.callService() ────┘
```

It looks and works like Home Assistant's own tile and dialog for a light, with sizes that were
measured there ([ADR 0022](adr/0022-a-card-like-home-assistants-own.md)).

It draws what the entities of a strip report, and does what somebody taps with ordinary actions. So
it holds no state, and nothing in the integration knows whether there is a card. Two attributes are
there for it: `gradients` of the list of palettes says where each palette has which colour, and
`members` of the light which lights the strip has. The first comes from `gradient()` in the core's
`palette.py`. With the second, the popup has a row for each light: a lightbulb that switches it on
and off, its name, which has Home Assistant open its own dialog for it, and a slider for its
brightness. All of that goes to the light itself and not to the strip, and the lightbulb and the name
work also while an effect plays, which then takes the bulb back with its next command
([ADR 0023](adr/0023-per-bulb-control.md#the-row-of-a-bulb)). The attribute `controls`, which is
there for everybody, decides whether the popup has a direction and the seconds per spot. The card
finds the entities for these by the device of the strip
([ADR 0021](adr/0021-a-card-without-dependencies.md#which-entities-belong-to-a-strip)).

## Effects and the manifest

A native effect is one file: a pure function, with a code that begins with `FAUXLED_`. It declares
by itself which controls it has, how many colours its ring takes from the palette, and in which
directions it runs. Its golden trace is stored: who is told what in which tick.
[AGENTS.md](../AGENTS.md) has the steps for adding one.

`CATALOGUE` has Solid first, and then the native effects in the order of their names. An effect has
a code for whatever is saved, and a name for people. `named()` finds an effect by the name that
somebody wrote, and `find()` by either. `find_saved()` is for what a strip has saved: it gives Solid
for an effect that an earlier version had
([ADR 0024](adr/0024-the-legacy-family-is-removed.md#what-a-strip-had-saved)).

`palettes.json` has WLED's 73 palettes, and after them FauxLed's own. A tool makes it from a clone
of WLED ([PARSE_NOTES.md](../tools/PARSE_NOTES.md)).

## Open questions

| Question | Status |
|---|---|
| How does the core get into Home Assistant? | **Settled** in Phase 2: inside the release, [ADR 0002](adr/0002-shipping-the-core.md) |
| Darkness against S5, flashing, RGBWW conversion | **Settled** in Phase 2, [ADR 0003](adr/0003-driving-real-lights.md) |
| Do real bulbs keep up, and does it look right (Q4, T2, T4)? | **Partly.** [Benchmarks.md](../Benchmarks.md) collects how many commands a second bulbs answer. A wave of six colours, sent by hand to five bulbs once a second, was completely smooth, [ADR 0025](adr/0025-the-tick-model.md#why). Version 0.7.0 has run on the same bulbs. Apart from its timing, it worked much better than what was there before. Version 0.8.0 has run on them with a new timing, and what came of it is not written down yet, [ADR 0027](adr/0027-the-pace-you-set.md#left-open). |
| Is it the bulbs that are slow, or the wait for their answers? | **Partly.** On the five bulbs, a single call returns after about 0.12 seconds, and the state that they report comes later. While all five were busy, a call took 0.6 seconds in both delivery modes. Why, is not known, [ADR 0027](adr/0027-the-pace-you-set.md#left-open). Native effects do not wait any more. |
| Does it stay below 5 % of a core (K5)? | **Settled** in Phase 4: just. 4.8 % with the work of Home Assistant itself, if the recorder leaves out the lights and their commands. A slider lowers the frame rate for slow servers and long strips, [ADR 0008](adr/0008-frame-rate-and-load.md). Not measured on a small server. |
| Which colours can a colour light not show (C3)? | **Undetermined.** Home Assistant does not say. Clipping is only reported for white lights. |
| Which controls does a strip have (P2, H2, H3)? | **Settled**, and changed with WLED's effects. What native effects use has a number or a list each, and `fauxled.set_colors` the three colours, [ADR 0024](adr/0024-the-legacy-family-is-removed.md#what-went-with-the-effects). |
| Colour and colour temperature on one strip (H2) | **Settled** in Phase 4. A temperature is plain white light, [ADR 0010](adr/0010-colour-temperature.md). |
| Scenes (H5) | **Partly.** Home Assistant brings back effect, brightness and the first colour or its temperature, and an integration cannot add to that. A scene can have the palette, the pace and the other numbers in it as well, as entities of their own. |
| Lowest and highest level, colour correction of a light (C5) | **Open.** Brightness and transitions can be calibrated. |
| Playlists and the previous effect (H3) | **Settled** in Phase 4. The core plays lists of looks; what they leave out is in [ADR 0007](adr/0007-playlists.md). |
| What does a bulb do when its next command comes, and which way does its colour take? | **Partly.** The five bulbs go on from the colour that they have by then, also in the middle of a fade. So fades need no overlap, [ADR 0025](adr/0025-the-tick-model.md#why). Which way they take is not known, [ADR 0016](adr/0016-which-way-a-colour-takes.md#left-open). It hardly matters for the steps of a rainbow. |
| Can a bulb fade its colour and its brightness at the same time? | **Open.** On five real bulbs, whites have come out different. In simulation, that is what happens to bulbs that can only fade one of the two, and plain light does not ask for both any more where that matters, [ADR 0003](adr/0003-driving-real-lights.md#a-colour-and-a-brightness-at-once). Native effects still do. Nobody has looked at the five bulbs since. |
| Why do bulbs stay lit that say that they are off? | **Open.** Two of the five did, in colours of an effect that was over. FauxLed avoids what is said to cause it, which has only been tried on simulated bulbs, [ADR 0003](adr/0003-driving-real-lights.md#bulbs-that-go-their-own-way). |
| How many commands a second does a mesh network carry? | **Open.** Five bulbs have carried 7.5 together, each with a colour and a brightness. At half a second per spot they get ten, and those of Runner Wave have only a colour. If that is too much, lights miss some ticks, [ADR 0027](adr/0027-the-pace-you-set.md#when-the-lights-cannot-keep-up). |
| What does the boundary lack for another brand? | **Open.** Home Assistant is the only backend for real lights, [ADR 0026](adr/0026-the-engine-and-its-backends.md#left-open). |
| What comes in the place of WLED's effects? | **Partly.** Candle is the first one that was made anew, [ADR 0025](adr/0025-the-tick-model.md#the-effects), and Runner Dark and Runner Random are two of our own, [ADR 0027](adr/0027-the-pace-you-set.md#runner-dark). Which ones follow is not decided. |
