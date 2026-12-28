# ADR 0024: the legacy family is removed

Date: 28 December 2026 · Status: accepted · Scope: the effects, everything that only the removed
ones needed, and what becomes of what a strip has saved. This supersedes
[ADR 0020](0020-the-legacy-prefix.md), [ADR 0004](0004-what-an-effect-knows-of-the-past.md) and
[ADR 0005](0005-particles-and-their-memory.md), and amends
[ADR 0006](0006-wleds-controls-in-home-assistant.md), [ADR 0013](0013-fades-next-to-frames.md) and
[ADR 0018](0018-the-native-catalogue.md).

*Amended later on 28 December 2026:* [ADR 0025](0025-the-tick-model.md) has rebuilt the three native
effects and added Candle, so there are five effects, and six with Dark Runner of
[ADR 0027](0027-the-pace-you-set.md#dark-runner). With that, `compiler.py` is gone as well, the
golden traces are new, and there is an intensity again. It is another one: what a strip has saved as
the intensity of one of WLED's effects is passed over, as this record says.

## Decision

1. **WLED's effects are removed**, all 134 whose names began with `L-`. No prefix and no alias is
   left, and none of their names leads to an effect.
2. **Four effects are left**: Solid, Aurora (native), Aurora 2 (native) and Runner. The other ten
   native effects are removed too.
3. **Solid is as it was, and keeps the frames.** They are there for the fades of plain light, and
   for nothing else.
4. **What only the removed effects needed is removed with them.** Nothing is kept for later.
5. **A strip that has saved a removed effect shows Solid instead**, and keeps everything else.
6. **Whoever asks for a removed effect gets an error**, and nothing changes.
7. **What the effects looked like stays written down**, in
   [removed-effects.md](../removed-effects.md) and [wled-1d-effects.md](../wled-1d-effects.md).

## Why

FauxLed computed every frame of WLED's effects exactly, and most bulbs could not show them. The five
that were measured answer 1.5 commands a second ([Benchmarks.md](../../Benchmarks.md)), and these
effects need ten. The prefix of ADR 0020 warned people of that. A warning does not make an effect
look better.

The ten native effects are not gone because of a fault that somebody found. The maintainer has
decided on a short list to go on from.

## Solid and the frames

Solid could have become a native effect that stands still. Then the frames, the frame rate, the
delivery mode and the tick rate would have gone as well. It stays as it is, because a strip would
behave differently otherwise:

- **A fade to another colour is drawn by the strip**, in light and frame by frame. So all lights
  change alike, also those that cannot fade by themselves. A native effect leaves the way to each
  light ([ADR 0016](0016-which-way-a-colour-takes.md)).
- **It is there after the transition that was asked for.** A native effect is there with its next
  knot.
- **Plain white uses the same path** ([ADR 0010](0010-colour-temperature.md)), with its rules for
  lights that have several modes.

While nothing changes, the strip draws frames and sends none of them (S5). What effects could ask of
a frame is gone: the time, chance, the past and particles. Solid only gets the settings and the
length of the strip.

**In the self-test, Solid goes from red to green to blue**, one second each. It was the only effect
left that needs frames, and by itself it would be one command. Without this, neither the self-test
nor the benchmark on real lights would say how many frames a light takes, and the two delivery modes
could not be compared.

## What a strip had saved

A snapshot has the code of the effect, and so has each entry of the playlist that was on.

| What was saved | What the strip shows |
|---|---|
| The code of one of the four effects | that effect |
| Something else that begins with `FX_MODE_`, `FAUXLED_` or `L-`, in capitals or not | Solid |
| Anything else | It is refused as a mistake, as before. |

`find_saved()` in the catalogue decides this, and only a snapshot goes through it.

- **Why Solid**, and not the first native effect: it is what a lamp does without FauxLed. Every
  light can show it, and it costs nothing. Nobody comes home after an update to a room that moves in
  colours that they did not choose.
- **Everything else stays**: whether the strip is on, its brightness, the three colours, the
  palette, the pace, and the place in the playlist. An entry takes as long as before, so the ones
  after it come at their time. Values that do not exist any more, such as `intensity`, are passed
  over.
- **The log says so once**, when the strip starts, with the codes.
- **It is one list of beginnings and not a list of 144 codes.** So it also holds for WLED's effects
  that FauxLed never had, and for a native effect that is removed one day.

**A name is another matter.** Somebody wrote it into an automation or a scene, and is there to mend
it. If FauxLed showed Solid then, the mistake would never come to light. So `named()` and `find()`
raise an error for it, and an action says that there is no such effect. ADR 0020 had promised that
the names from before the prefix stay valid for ever. That promise ends with the effects that they
led to.

## What went with the effects

| Removed | Because |
|---|---|
| `particles.py`, the memory of an effect, the clock of an effect, `ctx.before` | Nothing remembers anything any more. |
| Speed, intensity, the custom sliders and the checkboxes, with their services, numbers, attributes and fields in a playlist | No effect has them. |
| `speed` in `fauxled.set_speed`, which now needs `master_speed` | The same |
| `unsuitable_effects` and `unsuitable_reasons`, and white light in effects | Only Duet and Tide did not suit every strip. |
| `effects.json`, `parity.json`, `docs/parity.md` and `build_parity.py` | There is nothing to compare with WLED. |
| `bench_frame.py`, the golden frames | They measured and compared what WLED's effects draw. |
| The option `speed_entity` of the card | There is no such number. A card that still has it goes on without. |

Home Assistant forgets the two numbers for the speed and the intensity by itself when a strip
starts.

## What stays, and who needs it

| Kept | Who needs it |
|---|---|
| `compiler.py`, and `palettes.json` with WLED's 73 palettes | Runner and the auroras |
| `build_manifest.py` | It makes that file. It does not open anything about effects any more. |
| `rng.py` | The palette `* Random Cycle` |
| The three colours and `fauxled.set_colors` | Solid, and the four palettes that are made of them |
| Crossfades, the frame rate, the delivery mode and the tick rate | The fades of Solid |
| The golden traces | They have the same values as before for the three native effects. So these are still told the same, at the same moments. |

## Left open

- **What comes in the place of WLED's effects** is for another record. Nothing here prepares it.
- **Nothing of this has been tried on real lights.** Before the change and after it, the core gave
  the same frames and fades in 516 random runs of what is left.
