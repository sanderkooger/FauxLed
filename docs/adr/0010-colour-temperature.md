# ADR 0010: colour temperature, and Solid first

Date: 25 December 2026 · Status: accepted · Scope: Phase 4, the core and the integration

*Amended on 28 December 2026:* [ADR 0024](0024-the-legacy-family-is-removed.md) has removed WLED's
effects. Solid is still the first in the list, and the native effects follow. White light is as this
record says.

*Amended on 30 December 2026:* [A new strip](#what-a-new-strip-shows) is plain white of 2000 K, and
not orange any more.

## Decision

1. **The strip offers what its lights have**: colour if one of them can show colour, colour
   temperature if one of them has whites of a temperature, and both if there is both.
2. **On a strip with both, a temperature is plain white light.** It selects Solid in that white,
   whatever was on before. Nothing else is reported as a temperature there.
3. **An effect or a colour that is chosen after it** brings the strip back to colours.
4. **Each light shows plain white in the way that it does best**: with its white LEDs if it has
   whites of a temperature, and else as a colour or by its brightness alone.
5. **Between colours and plain white there is a cut, and between two whites a fade** (S4).
6. **Solid is the first effect in every list that people see**, and the others follow by name.
7. **A new strip shows plain white of 2000 K.** *(Added on 30 December 2026.)*

Codes such as S4 refer to [requirements.md](../requirements.md).

## What was missing

A strip of bulbs that have colour as well as white, such as IKEA's KAJPLATS, offered only colour.
Its dialog had no slider for the temperature, although that of each bulb has one. An action with a
temperature worked, but Home Assistant turned it into an RGB colour first, and that became the first
colour of the effect:

- 59 of the 135 effects do not show their first colour as WLED presets them. There, nothing
  happened.
- In the others, the white was the wrong one. FauxLed translates RGB for an `xy` light as Home
  Assistant does, as if red, green and blue were those of a lamp with strong colours. So for the
  white of 2700 K, the light is told about (0.52, 0.39), while light of 2700 K is at (0.46, 0.41).
  The nearest white to what it is told is one of 1950 K. For 4000 K, it is one of 3100 K.

So the only way to a real white is the light's own mode for it.

## What a temperature means

| A temperature could… | What speaks for or against it |
|---|---|
| **select Solid in that white** | The strip shows what was asked for, from every effect. Effect, colour mode and temperature describe the look completely, so a scene brings it back. |
| become the first colour of the effect that is on | Nobody would see it in 59 effects. In the others, the state would name a temperature while the lights show colours. |
| pause the effect until something else is chosen | The strip would have a second state next to its effect. WLED has nothing like it, and every service would need a rule for it. |

The first one it is. The details:

- **The state is what was set.** The first colour of `Settings` is either an RGB colour or a
  temperature, and is never turned into the other. So 2689 K comes back as 2689 K, also after a
  restart. A temperature that none of the lights can show becomes the nearest that one of them can.
- **The brightness stays as it is** (S5), and a playlist ends, as with any other choice of an
  effect.
- **An effect can be in a white**: with both in one action, the white is the first colour of the
  effect. The same goes for an effect that is chosen while the strip is white. The strip then
  reports a colour, because it shows colours.
- **On a strip of white lights only**, a temperature is the only colour that an effect can have. So
  it stays the first colour of the effect that is on, as before. Only the state is new: it used to
  say 3007 K for 3000 K.

**Colour stays RGB.** We were asked for `hs` or `xy`. WLED's colour selectors hold RGB, so with RGB
no conversion changes [what the user chose](0003-driving-real-lights.md#the-strip-as-a-light), and
Home Assistant's dialog shows the same colour wheel for all three.

## What a light is told

| The light has | For plain white light, it is told |
|---|---|
| `color_temp`, with or without colour | the temperature |
| `rgbww` without `color_temp` | how much of its cold and its warm LEDs, with the stronger of the two at full |
| `rgb`, `rgbw`, `xy` or `hs` only | the colour that white has. Nobody knows which white the LED of an `rgbw` light is. |
| brightness only | its full level, times the brightness of the strip |

**A mixture** offers whatever one of its lights has, also if no light has both. Its range goes from
the warmest white of any light to the coldest. A light that cannot follow shows the nearest white
that it has. If that is more than 5 mireds away, the log, the diagnostics and the self-test say that
the light cannot show everything (C3).

*Amended on 30 December 2026:* **A white that none of the lights has** is told to them as the
nearest that one of them can show, and that is no reason for a warning. The state of the strip says
which one it is, so it promises nothing else. A light that cannot follow the others is still
reported.

**An effect never uses the temperature of a light that has colour**, not even where it is white.
Otherwise the light would go back and forth between two modes, which S4 excludes.

## What a new strip shows

*Added on 30 December 2026.* Up to version 0.10.0, a new strip was orange, `[255, 160, 0]`, as a new
WLED strip is. Sander had set his to 2000 K, and wrote: "This is the correct temp for warm white.
Make it so." So a new strip now begins with that, and so does an entry of a playlist that names no
colour. The card has [the same white](0022-a-card-like-home-assistants-own.md#the-preset-colours)
among its presets.

- **It is a temperature and not a colour.** Lights with whites of their own use these, and nobody
  has to mix anything. The orange was a colour that every model mixes in its own way.
- **Lights that are not that warm** show their warmest white. Nobody has asked for the 2000 K of a
  new strip, so it must not begin with a warning in the log. Many lights begin at 2200 K or more.
- **Lights with colours only** get `[255, 139, 22]`, which is what this white is in RGB. Lights that
  can only be dimmed get their full level. From the orange, they had its lightness.
- **On lights that have both**, the first colour or effect that somebody chooses comes with a cut,
  as after any other white. From the orange, it was a fade.
- **What is made of the first colour** has this white as a colour, such as Candle and the palette
  `* Color 1`. Runner Random [still has a rainbow](0027-the-pace-you-set.md#runner-random).
- **A strip that is there already keeps its colour**, also if that is the old orange. It has saved
  that, and nobody can tell whether it was chosen.

## Fades

S4 allows no crossfade between a state of colour and one of temperature. We first let the strip fade
in colours, and told the lights the temperature at the end, when both should look the same. They do
not: see the numbers above. Every fade would have ended with a jump from orange to white.

- **Colour to white, and back:** a cut, for the whole strip, if one of its lights has both. The
  brightness still takes the time of the transition. *Amended on 30 December 2026:* the light is
  told so without a transition. Before, it had that of a frame, which is a tenth of a second.
  *Amended on 31 December 2026:* it hears of its brightness once it has answered that, and of
  neither of them before it is on ([ADR 0003](0003-driving-real-lights.md#on-first)).
- **White to white:** a fade in equal steps of mireds, the scale on which equal steps look equal.
  The lights get whole mireds, because Zigbee and Matter count in those. The strip remembers the
  rest, so that a fade of ten minutes does not stand still.
- **On all other strips**, no light has to change its mode, so everything fades as before.

## What Home Assistant's dialog shows

We installed the bundle in a Home Assistant 2026.12.3 of our own, with simulated lamps of every
kind, and used the dialog in a browser:

| The strip has | Buttons below the brightness | Favourites |
|---|---|---|
| lights with both, or some of each | colour, temperature | four whites, four colours |
| lights with colour only | colour | four whites, made of colours, and four colours |
| lights with white only | temperature | four whites |
| lights with brightness only | none | none |

- All of them have the list of effects below that, with Solid on top.
- Dragging the slider for the temperature ends Rainbow at once. The lights then get temperatures
  only, on their way to the last one.
- **The buttons do not depend on the effect.** The colour stays on offer in Rainbow, which does not
  show it. The strip reports the mode `brightness` there, but the dialog does not look at that.

## The order of the effects

Solid is plain light, and what people look for when they want no effect. In a list by name, it was
number 102 of 135.

- **One function has the order**: `listed()` in the core. The list of the light, the next and the
  previous effect, `fauxled list` and the gallery all use it. `fauxled list` used to ignore
  capitals, and the gallery had WLED's order.
- **WLED's own order stays where it means something**: in the manifests, `fauxled list --json`, the
  table in [parity.md](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/parity.md) and the
  self-test.

*Since then*, the [native effects](0013-fades-next-to-frames.md) have come between Solid and the
others, and those have got [a prefix](0020-the-legacy-prefix.md). Their order is the same, and the
self-test follows the list now.

## Left open

- **Real bulbs.** Nothing of this was tried on real ones. How long they take to change from colour
  to white, and whether they show something else on the way, is up to them.
- **Effects in a white** are more orange than that white on a light that has both, as the numbers
  above say. The strip could tell `xy` lights where white really is. But then it would show colours
  in another way than Home Assistant does.
- **Whites elsewhere.** The second and the third colour and those of a playlist are RGB only.
- **Slow fades between two colours** are uneven, and were before this decision. Each frame goes on
  from the colours of the last one, which are whole numbers, and in a slow fade the steps are too
  small for that. From orange to blue in five minutes, the strip stands still for four, and hurries
  in the last one. What the fades between whites do would help here too.
