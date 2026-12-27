# ADR 0022: a card like Home Assistant's own

Date: 27 December 2026 · Status: accepted · Scope: how the card looks, and what a finger does on it.
This amends the tile and the popup of [ADR 0021](0021-a-card-without-dependencies.md), which says
what the card is made of and how a browser gets it.

## Decision

1. **The tile has the measures of Home Assistant's own** for a light with a slider, in
   [every theme](#themes-and-a-border-of-0).
2. **A short press of the icon switches the strip, and a long one opens the popup.** So does a tap
   anywhere else on the tile, save on the slider.
3. **The popup is Home Assistant's dialog for a light, with the slider on its side.** It shows one
   control at a time: the brightness, the colour or the colour temperature. The dots below it choose
   which. Then come eight preset colours and the effect.
4. **Palette and direction are all that we add.** They are lists like the one of the effects, and
   come after it.
5. **Nothing was copied.** We measured in a browser what Home Assistant shows, looked at the actions
   that it sends, and drew and wrote all of it ourselves.

## Why

The card stands between the tiles of other lights, which people use all day. If it is as tall, has
its slider in the same place and does the same on a tap, nobody has to learn it. The first card, in
0.5.0, had the wheel, the temperature and the lists all below each other, and a tap on its icon
opened the popup.

| Instead | Why not |
|---|---|
| A slider that stands upright, as in Home Assistant's dialog | It is 320 pixels high, and the popup has to have room for the palettes too. |
| A thin line with a round handle on the tile | Home Assistant's own tile has a bar of 42 pixels, with a small upright handle. |
| The wheel and the temperature at the same time | A light shows a colour or a white, and never both. |
| Elements of Home Assistant, which look like this already | A card [is not promised any of them](0021-a-card-without-dependencies.md#why). |

## The tile

These are the pixels of a tile with a slider in Home Assistant 2026.12.3. The card has the same ones,
to within half a pixel. In 2026.2.3, the tile of Home Assistant is 0.8 pixels taller.

| What | Pixels |
|---|---|
| Height and corners | 110 and 12 |
| Row with the icon and the texts | 56 high, 10 from the sides |
| Icon | a circle of 36 with a drawing of 24, and 10 from there to the texts |
| Name | 14, in a line of 22.4 |
| State | 12, in a line of 14.4, and in the same colour as the name |
| Slider | 42 high with corners of 12, and 12 from the sides and from the bottom |
| Bar of the slider | corners of 8, and 11 long at 0 % |
| Handle | white, 4 wide and 21 high, 5 from the end of the bar |

The circle and the empty part of the slider have the colour of the light at a fifth of its strength.
A finger can also hit the icon up to 6 pixels beside it.

### Themes, and a border of 0

Some themes have no border, and write `ha-card-border-width: 0`. CSS takes a 0 for a length, but not
in a sum: `calc(12px - 0)` is an error, and a browser leaves out the whole line. The card in 0.5.0
took the border off its distances. So in such a theme, its tile had no margins at all: the icon was
at the very edge, and the slider went from one side to the other.

**So nothing may be added to a variable of the theme, or taken off it.** `tests/js/css.mjs` works out
lengths like a browser, and a test measures the tile with a border of `1px`, of `0` and of `0px`.

## A short press and a long one

| On the icon | The card |
|---|---|
| A press of less than 500 ms, the space bar or Enter | calls `light.toggle` |
| A press of 500 ms, Shift+Enter or the menu key | opens the popup |
| A finger that leaves the icon, moves more than 10 pixels or scrolls the page | does not take it for a long press any more |
| The right button of a mouse | does nothing |

The 500 ms are those of Home Assistant's own card for a button: it switched a light after 499 ms, and
opened the dialog after 530. Two things are different here:

- **The popup comes while the finger is still down.** Home Assistant waits until it lifts, and shows
  a circle in the meantime. Nothing more happens here when it lifts.
- **The icon has a long press at all.** That of Home Assistant's own tile has none until somebody
  chooses one, and switches the light however long one holds it.

## The dots

The first dot calls `light.toggle`. The other three choose the control:

| When | The popup shows |
|---|---|
| It opens | what the strip shows, by its `color_mode`: the wheel for `hs`, `rgb`, `rgbw`, `rgbww` and `xy`, the temperature for `color_temp`, and else the brightness |
| Somebody taps a dot | the control of this dot. The strip is told nothing. |
| Somebody taps a preset colour | the temperature for a white that is sent as one, and else the wheel |
| The strip changes | what it did before |
| The lights cannot do what was chosen | the brightness, until they can again |

Home Assistant's dialog always begins with the brightness. A control has its value above it, as in
"Brightness · 44 %", and there is no dot for what the lights cannot do.

### Their measures, and those of the rest

| In pixels | Home Assistant's dialog | The popup |
|---|---|---|
| Top | 68 high, with buttons of 48 | the same |
| Title | 20, in a line of 24 | the same |
| Brightness | 130 wide and 320 high, corners of 36 | as wide as the popup and 48 high, corners of 24, a white handle of 10 by 32 |
| Colour wheel | 320 | 240 |
| Dots | 48 each, in a box with corners of 28 | the same |
| Colour and temperature among the dots | discs of 28 | the same |
| The dot that is chosen | a circle of 40 in the colour of the text, or a ring of 40 around the disc | the same |
| Preset colours | circles of 40, four in a row, with 16 in between | the same |
| Effect | 120 wide and 48 high, corners of 12 | as wide as the popup and 48 high, corners of 12 |

## The preset colours

They are the ones that Home Assistant's dialog has as long as nobody has chosen others. We tapped
each of them and looked at what it sends. [The guide](../guide.md#the-preset-colours) has the values.

- **The first four are whites**, in even steps from the warmest to the coolest white of the light. A
  light that has colours but no whites gets colours that look like them.
- **A light without colours** has only the whites, and one that can only be dimmed has no presets.
- **The one that the strip shows has a ring.** Bulbs round what they are told, and report that. So a
  white may be 1 % off, and a colour a twentieth of the way from the middle of the wheel to its edge.

## The lists

| Part | What is there |
|---|---|
| The box | the name of the list, the colours of the palette, what is chosen, and an arrow |
| The list, below its box | one line for each choice, with its colours or a note, and a mark at the one that is chosen |

A list stays open after a choice, so that one can try one palette after another. Only one is open at
a time. An effect that does not suit the strip is pale, says why and does nothing. The direction is
only there if the effect has one.

Home Assistant's own box for the effect is narrower, has its label above the value and no arrow. Ours
is as wide as the popup, because the colours of a palette need room.

## How it was tried

In the frontends of 2026.12.3 and 2026.2.3, with simulated lights: with a mouse, the keyboard and a
finger in Chromium, and with a mouse and the keyboard in Firefox. The numbers above come from
Chromium.

## Left open

- **Other favourites.** Home Assistant lets people choose their own preset colours for a light. It
  does not tell a card about them, so ours always has the first eight.
- **Another release of Home Assistant** may change its tile. Nobody has promised these numbers, so
  somebody has to measure again then.
- **Safari, real lights and Google Cast**, as in
  [ADR 0021](0021-a-card-without-dependencies.md#left-open).
