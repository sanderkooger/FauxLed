# ADR 0006: WLED's controls in Home Assistant

Date: 25 December 2026 · Status: accepted · Scope: Phase 4, the integration

*Amended on 28 December 2026:* [ADR 0024](0024-the-legacy-family-is-removed.md) has removed the
speed, the intensity, the custom sliders and the checkboxes, because only WLED's effects had them.
The master speed, the palette and the three colours are as this record says. The number
`number.…_intensity` is a new one, and says how long the lights of a native effect fade
([ADR 0025](0025-the-tick-model.md#the-intensity)).

## Decision

1. **Every control has a service and an attribute** (P2, H3). `set_colors`, `set_custom_sliders` and
   `set_checkboxes` join the services for speed, intensity and palette.
2. **They have WLED's scales and WLED's defaults.** So the third custom slider goes from 0 to 31,
   and all others go from 0 to 255.
3. **What means the same in every effect is an entity too** (H2): a slider for the speed, the
   intensity and the master speed, and a list for the palette.
4. **The attribute `controls` says what the effect has**, and what WLED calls it.
5. **The strip holds the values, and nothing else does.** An entity shows what the strip has now,
   whoever changed it.

Codes such as H2 refer to [requirements.md](../requirements.md).

## The services

Each of the three has a field for each of its three controls. One field is enough, and the others
stay as they are, as in `set_speed`. The fields are called `color1` to `color3`, `custom1` to
`custom3` and `check1` to `check3`: the core calls them that, and WLED numbers them in the same way.

- **The third custom slider ends at 31**, because it does in WLED, as its documentation says. Its
  default is 16. On a scale to 255, that would be 132, and no value from WLED would mean the same
  here (P2).
- **The first colour** can be set in two ways, with `color1` and with the colour of the light. They
  are the same thing. A [temperature](0010-colour-temperature.md) is a third way, for the light
  only.
- **`previous_effect`** is the counterpart of `next_effect`. While a
  [playlist](0007-playlists.md) plays, both go through its entries.
- **No service for everything at once.** It would be a second way to do what six services do.

## The entities

| Entity | Shows and changes |
|---|---|
| `number.…_effect_speed` | the speed slider of the effect, 0–255 |
| `number.…_effect_intensity` | the intensity slider of the effect, 0–255 |
| `number.…_master_speed` | the speed of the whole strip, 0.1–5 |
| `select.…_palette` | the palette, one of 73 *(74 since 28 December 2026: Christmas is FauxLed's own)* |

The strip also has a slider for the [frame rate](0008-frame-rate-and-load.md), which is a setting
and not part of the look.

*Added on 26 December 2026:* native effects have controls that WLED does not know. Two of them,
`number.…_seconds_per_spot` and `select.…_direction`, follow the rules below
([ADR 0014](0014-knots-and-seconds-per-spot.md)). `number.…_softness`, `number.…_depth` and
`number.…_width` do not: each is unavailable while an effect is on that does not have it
([ADR 0018](0018-the-native-catalogue.md#the-controls)). Neither do the frame rate and the delivery
mode, which are unavailable while a native effect is on
([ADR 0013](0013-fades-next-to-frames.md#entities-that-come-and-go)).

- **They change nothing about the light.** Effect, brightness and first colour stay where Home
  Assistant expects them.
- **An effect without a speed leaves the slider as it is.** If the entity became unavailable then,
  an automation that sets the speed before the effect would fail, and nobody would see why.
- **After a restart, the light comes first.** It brings back what the strip showed. Otherwise the
  sliders would show the values of a new strip for a moment. That would be in the history, and could
  start an automation.

**Why the other controls have none.** Custom sliders and checkboxes mean something else in every
effect: the first slider has 17 names in the 22 effects that use it. WLED hides those that an effect
does not have, and labels the others. An entity cannot do that. Six more of them on every strip,
called "Custom slider 1" and so on, would do nothing in 87 of 135 effects and explain nothing in the
rest. The second and third colour would have to be lights, and "switch off all lights" would then
mean them too. So these are services, and `controls` says when they are of use.

## Scenes (H5)

A scene can hold these entities next to the light. Home Assistant tells them all their values at the
same time. If the effect of the scene brings its own speed or palette, as 40 of 135 do, that can
arrive last, and win. The next time the scene is chosen, the effect is on already, and everything is
right. A script that sets the effect first is right the first time.

The other controls cannot be in a scene. Home Assistant decides which attributes of a light it
keeps, and an integration cannot add to that.

## Left open

- **A saved look.** A script can set everything, but nothing collects the settings of a strip for
  it. WLED's presets do.
