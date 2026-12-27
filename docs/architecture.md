# Architecture

How FauxLed is built. The reasons and the measurements are in twenty-three decision records:
[ADR 0001](adr/0001-engine-design-and-language.md) about the engine,
[ADR 0002](adr/0002-shipping-the-core.md) about packaging,
[ADR 0003](adr/0003-driving-real-lights.md) about driving lights,
[ADR 0004](adr/0004-what-an-effect-knows-of-the-past.md) about what an effect knows of the past,
[ADR 0005](adr/0005-particles-and-their-memory.md) about particles and their memory,
[ADR 0006](adr/0006-wleds-controls-in-home-assistant.md) about WLED's controls in Home Assistant,
[ADR 0007](adr/0007-playlists.md) about playlists,
[ADR 0008](adr/0008-frame-rate-and-load.md) about the frame rate and what a strip costs,
[ADR 0009](adr/0009-releases-from-commit-messages.md) about releases,
[ADR 0010](adr/0010-colour-temperature.md) about colour temperature and the order of the effects,
[ADR 0011](adr/0011-readback-or-send-only.md) about waiting for the lights, or not,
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
and [ADR 0023](adr/0023-per-bulb-control.md) about the brightness of each bulb.
Codes such as R2 refer to [requirements.md](requirements.md), the specification.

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
| Manifests of effects, palettes and parity, and their loaders | `data/`, `manifest.py` | built |
| Colour types, conversions and blending | `color.py` | built |
| Palettes | `palette.py` | built |
| Seeded randomness | `rng.py` | built |
| Effect API and registry | `effect.py` | built |
| Particles: motion, collisions, tails and light | `particles.py` | built |
| Effects, one file each | `effects/` | 135 of WLED's 165 |
| Native effects: what one consists of, their pace, and what lights and networks can take | `native.py` | built |
| Which colours of a palette there is time for | `compiler.py` | built |
| The native effects, one file each | `natives/` | 13 |
| Which light needs which fade, and when | `planner.py` | built |
| All effects in one list, in the order in which people see them (H2) | `catalogue.py` | built |
| Playlists: which look is on at which moment (H3) | `playlist.py` | built |
| Strip: time, playlists, particles, crossfades, skipped targets, fades, saved state | `engine.py` | built |
| Lists and previews (D5) | `cli.py` | built |

**The integration**, in `custom_components/fauxled/`:

| Part | Location | Status |
|---|---|---|
| Finding the core, in a release or a checkout | `_core.py` | built |
| Loop of a strip, for frames and for fades, its worker thread and its saved state | `runtime.py` | built |
| Pace, latency and failures of one light, in both delivery modes (S6–S8, K2) | `fixture.py` | built |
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
order the user chose. A five-bulb strip behaves like a five-pixel WLED strip. There is no virtual
resolution and no reduction step; R2 replaces the older wording in §0 and P4 of the requirements.

## One frame

`Strip.advance(elapsed_ms)` draws a frame, without any I/O. The integration calls it with the time
that passed on a monotonic clock:

1. **Playlist.** If one is being played, find out which entry is on by now. An entry begins at its
   own moment: the time before it still belongs to the old look, and the rest to the new one
   ([ADR 0007](adr/0007-playlists.md)).
2. **Time.** Add the elapsed time, multiplied by the master speed, to the strip time. Multiply it by
   the effect's speed slider as well and add that to the effect time. Time is added up, so a change
   of speed never makes a jump (P2a), and the tick rate does not matter (R5).
3. **Particles.** If the effect has some, take them on to that time, in steps of 25 ms
   ([ADR 0005](adr/0005-particles-and-their-memory.md)). The strip keeps them until the next frame.
4. **Effect.** Ask the effect for the colour of each pixel (R1). It looks up its colours in a
   palette and its random numbers by key (R4). All that it can know of the past is where its
   particles are, and what the strip showed before the last change of its look
   ([ADR 0004](adr/0004-what-an-effect-knows-of-the-past.md)).
5. **Crossfade.** After a change that shows, move part of the way from the colours shown now to the
   new ones, without passing through white (S4). Plain white light, Solid in a white that was chosen
   by its temperature, fades to another white on the scale of temperatures. If the lights have a
   mode of their own for it, the change between it and colours is a cut
   ([ADR 0010](adr/0010-colour-temperature.md)).
6. **Targets.** Return a `Frame` with a target for each fixture, marked as changed if it differs
   enough from what was last sent (S7). If the strip is plain white light, the frame has its
   temperature too, for the lights that can be told one.

```text
effect ─► palette ─► strip colour ─► crossfade ─► target │ ─► fixture mapping ─► light service call
                        fauxled                          │        custom_components/fauxled
```

Colours are blended in Oklab (S3). A conversion that cannot hold a colour says so (C3).

## From a frame to the lights

`Runtime` does this for one strip, ten times a second or less often if the user wants that:

```text
event loop      Fixture.order: is the light free?                      Fixture.take: send, measure
                               │                                                    ▲
worker thread                  └─► Strip.advance ─► Adapter.command, if it is free ─┘
```

- **Threads.** The event loop only keeps time and sends. Everything that computes, and every change
  of the strip, happens in the one worker thread of the strip (K7), because a `Strip` has no locks.
- **Sending.** Each command has a transition that lasts until the next one, so the light moves
  smoothly between frames (S2). Lights are told one by one, not as a group (K2). A light never gets
  a second command while one is under way: frames are dropped, never queued (S6). `Strip.resend()`
  makes up for a dropped target, and brings a lost light up to date when it returns (S8).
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

## One fade

A native effect has no frames ([ADR 0013](adr/0013-fades-next-to-frames.md)). It is a path of
colours that slides past the lights. The path is made of straight edges, which are joined at knots,
and a light gets one command for every knot that reaches it
([ADR 0014](adr/0014-knots-and-seconds-per-spot.md)). While such an effect is on, the strip has a
`Planner`, which knows what every light was told last:

```text
event loop      Fixture.lamp: is it free,                              Fixture.begin: send, count
                and how long does it take?                                          ▲
                               │                                                    │
worker thread                  └─► Strip.let_pass ─► Strip.plan ─► Adapter.command ─┘
```

1. **Time.** `Strip.let_pass(elapsed_ms)` moves the path on, and a playlist with it. Places and
   times are counted in spots, so another pace changes how long a spot takes, and nothing else.
2. **Limits.** `shortest_fade()` says from the last answers of all lights how long a fade has to be.
   If the knots are too close together for that, they move apart, or a palette loses those that one
   would miss the least ([ADR 0017](adr/0017-the-palette-compiler.md)).
3. **Edge.** The planner asks the effect on which edge a light is. That is a pure function of the
   light, the phase and a `Course`, which holds all that stays the same until something is changed.
4. **Aim.** The light is sent to the first knot that is at least one busy time ahead, and arrives
   there together with the path ([ADR 0015](adr/0015-when-a-light-gets-its-next-fade.md)). A light
   that is slower than its next fade sets out earlier, if it rests.
5. **Sleep.** The plan also says after how many seconds the next light needs something. The loop
   sleeps until then, or until a light has answered or something was changed.

- **One loop.** `Runtime` goes from frames to fades and back when the strip shows an effect of the
  other family, also in the middle of a playlist. Then every light is told everything.
- **Delivery mode.** While fades are played, `Fixture` waits for the lights in any case, because
  their answers are what the loop goes by.
- **Previews.** `Strip.advance()` works for native effects too. It shows what lights would do that
  are always in time and go straight from one colour to the next
  ([ADR 0016](adr/0016-which-way-a-colour-takes.md)).
- **Whites.** An edge goes from one colour to another, or from one temperature of white to another.
  Tide is made of the latter, so the strip knows which whites all of its lights have.
- **Not every effect suits every strip.** `Strip.select`, `Strip.play` and `Strip.restore` raise an
  `UnfitError` for one that does not, and change nothing. The integration turns that into a message
  ([ADR 0018](adr/0018-the-native-catalogue.md#what-does-not-suit-a-strip)).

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
it holds no state, and nothing in the integration knows whether there is a card. Three attributes
are there for it: `gradients` of the list of palettes says where each palette has which colour,
`unsuitable_reasons` of the light why an effect is refused, and `members` which lights the strip has.
The first comes from `gradient()` in the core's `palette.py`. With the last, the card changes the
brightness of a single light, and tells that light itself and not the strip
([ADR 0023](adr/0023-per-bulb-control.md)). The attribute `controls`, which is there for everybody,
decides what the popup has for an effect: a direction or none, and seconds per spot, a speed or
neither. The card finds the entities for these by the device of the strip
([ADR 0021](adr/0021-a-card-without-dependencies.md#which-entities-belong-to-a-strip)).

## Effects and the manifest

An effect is one file: a pure function, registered under WLED's `FX_MODE_*` code, and a second one
if it has particles. Its name, controls and defaults come from `effects.json` and are not repeated
in code (D6). [AGENTS.md](../AGENTS.md) has the steps for adding an effect.

`parity.json` says for each of WLED's 219 effects whether it is implemented, planned, partial or out
of scope, and why (P6). It has the native effects as well, and says of every effect which family it
belongs to and what people see it called. A tool derives it from `effects.json` and the registries,
and the tests fail if it is out of date or if an effect that counts as implemented does not draw its
golden frames. [parity.md](parity.md) shows the list to people, and `fauxled list` its numbers.

A native effect is one file too, with a code that begins with `FAUXLED_`. There is no manifest for
it, so it declares by itself which controls it has, how many fades a light makes in a wave, how it
uses its palette, and which strips it suits. Instead of frames, its golden trace is stored: who is
told what, and when.

`CATALOGUE` has both families: Solid first, then the native effects, and then WLED's. An effect has
a code for whatever is saved, and a name for people. For one of WLED's, that is WLED's name after
the prefix `L-`. `named()` finds an effect by the name that somebody wrote, and `find()` by what was
saved. Both also know WLED's names without the prefix, which people saw here before
([ADR 0020](adr/0020-the-legacy-prefix.md)). Behind these two functions there are only codes.

## Open questions

| Question | Status |
|---|---|
| How does the core get into Home Assistant? | **Settled** in Phase 2: inside the release, [ADR 0002](adr/0002-shipping-the-core.md) |
| Darkness against S5, flashing, RGBWW conversion | **Settled** in Phase 2, [ADR 0003](adr/0003-driving-real-lights.md) |
| Do real bulbs keep up, and does it look right (Q4, T2, T4)? | **Partly.** On five IKEA spots, the self-test passed all effects ([CHANGELOG.md](../CHANGELOG.md)). [Benchmarks.md](../Benchmarks.md) collects how many frames a second bulbs reach. How it looks next to a WLED strip, and how it does over a day, is open. |
| Is it the bulbs that are slow, or the wait for their answers? | **Open.** A strip can do without the wait, and [Benchmarks.md](../Benchmarks.md) has a row for each way. For Matter, the code of Home Assistant says that it makes no difference, [ADR 0011](adr/0011-readback-or-send-only.md). |
| Does it stay below 5 % of a core (K5)? | **Settled** in Phase 4: just. 4.8 % with the work of Home Assistant itself, if the recorder leaves out the lights and their commands. A slider lowers the frame rate for slow servers and long strips, [ADR 0008](adr/0008-frame-rate-and-load.md). Not measured on a small server. |
| Which colours can a colour light not show (C3)? | **Undetermined.** Home Assistant does not say. Clipping is only reported for white lights. |
| Controls without a service: colours 2 and 3, custom sliders, checkboxes (P2, H3) | **Settled** in Phase 4. Each has a service and an attribute, [ADR 0006](adr/0006-wleds-controls-in-home-assistant.md). |
| Entities for speed, intensity and palette (H2) | **Settled** in Phase 4: three sliders and a list, [ADR 0006](adr/0006-wleds-controls-in-home-assistant.md) |
| Colour and colour temperature on one strip (H2) | **Settled** in Phase 4. A temperature is plain white light, [ADR 0010](adr/0010-colour-temperature.md). |
| Scenes (H5) | **Partly.** Home Assistant brings back effect, brightness and the first colour or its temperature, and an integration cannot add to that. Since Phase 4, a scene can have the speeds, the intensity and the palette in it as well, as entities of their own. |
| Lowest and highest level, colour correction of a light (C5) | **Open.** Brightness and transitions can be calibrated. |
| Playlists and the previous effect (H3) | **Settled** in Phase 4. The core plays lists of looks; what they leave out is in [ADR 0007](adr/0007-playlists.md). |
| What does a bulb do in the middle of a fade, and which way does its colour take? | **Open.** Nobody has filmed one yet. Whether fades should overlap depends on it, [ADR 0015](adr/0015-when-a-light-gets-its-next-fade.md#the-overlap), and so does what a wide step between two colours looks like, [ADR 0016](adr/0016-which-way-a-colour-takes.md#left-open). |
| How many commands a second does a mesh network carry? | **Open.** Five bulbs have carried 7.5 together. Native effects send five at most, [ADR 0014](adr/0014-knots-and-seconds-per-spot.md#left-open). With more, Weather and the auroras would be quicker on long strips, [ADR 0018](adr/0018-the-native-catalogue.md#left-open). |
| Two auroras, one of WLED's and a native one | **Settled.** The native ones have " (native)" behind their names for good. WLED's is shown as L-Aurora, and "Aurora" still leads to it, [ADR 0020](adr/0020-the-legacy-prefix.md#the-names-of-native-effects). |
| Should Rainbow Runner use `cover`, like the later effects? Over a dark first colour, its block gets darker between two bulbs. | **Open.** It would change how a built effect looks. |
| Where do effects with a memory keep it? | **Settled** in Phase 3. The strip keeps it for them: one frame of the past for Slow Transition and Percent, [ADR 0004](adr/0004-what-an-effect-knows-of-the-past.md), and the particles of the 11 particle systems, [ADR 0005](adr/0005-particles-and-their-memory.md). All others do without, even Fire 2012. |
