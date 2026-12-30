# ADR 0022: a card like Home Assistant's own

Date: 27 December 2026 · Status: accepted · Scope: how the card looks, and what a finger does on it.
This amends the tile and the popup of [ADR 0021](0021-a-card-without-dependencies.md), which says
what the card is made of and how a browser gets it.

*Amended on 28 December 2026:* The slider for the pace is there for the seconds per spot only. The
one for WLED's speed is gone with these effects ([ADR 0024](0024-the-legacy-family-is-removed.md)).

*Amended on 30 December 2026:* [Warm white](#the-preset-colours) is 2000 K, and the row of a bulb
begins with [a lightbulb](0023-per-bulb-control.md#the-row-of-a-bulb), which switches the bulb like
the icon on the tile. If a finger slips away from one of them,
[nothing is switched](#a-short-press-and-a-long-one).

## Decision

1. **The tile has the measures of Home Assistant's own** for a light with a slider, in
   [every theme](#themes-and-a-border-of-0).
2. **A short press of the icon switches the strip, and a long one opens the popup.** So does a tap
   anywhere else on the tile, save on the slider.
3. **The popup is Home Assistant's dialog for a light, with the slider on its side.** It shows one
   control at a time: the brightness, the colour or the colour temperature. The dots below it choose
   which. Then come eight preset colours and the effect.
4. **Palette, direction, the pace of the effect and the bulbs are all that we add.** The first two
   are lists like the one of the effects. The pace is [a thin slider](#the-pace-of-the-effect),
   right below the effect. Each bulb has [one too](0023-per-bulb-control.md), below the palette.
   *(Amended on 27 December 2026: up to 0.5.1, the popup had no pace and no bulbs. Amended on 29
   December 2026: as long as no effect is playing, the name of a bulb opens
   [its own dialog](0023-per-bulb-control.md#the-dialog-of-a-bulb). Amended on 30 December 2026: the
   lightbulb in front of it switches the bulb, and opens that dialog with a long press.)*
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
| A finger that leaves the icon, moves more than 10 pixels or scrolls the page | does nothing, also if it comes back before it lifts |
| The right button of a mouse | does nothing |

The 500 ms are those of Home Assistant's own card for a button: it switched a light after 499 ms, and
opened the dialog after 530. Three things are different here:

- **The popup comes while the finger is still down.** Home Assistant waits until it lifts, and shows
  a circle in the meantime. Nothing more happens here when it lifts.
- **The icon has a long press at all.** That of Home Assistant's own tile has none until somebody
  chooses one, and switches the light however long one holds it.
- **A finger that slips is no short press either.** *(Amended on 30 December 2026. Up to 0.11.0, it
  was only no long one any more, and still switched the strip if it lifted on the icon.)* Home
  Assistant's own tile switches the light after a slip of 15 pixels on its icon, in both versions,
  and with a mouse even after one has dragged away from the icon and back.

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
"Brightness · 44 %", and there is no dot for what the lights cannot do. So that one sees all this,
the popup always opens at its top. *(Amended on 29 December 2026: browsers remember how far it was
scrolled, and it began there before.)*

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
  light that has colours but no whites gets colours that look like them. *(Amended on 30 December
  2026: some lights have [Warm white](#warm-white) in the place of the second one.)*
- **A light without colours** has only the whites, and one that can only be dimmed has no presets.
- **The one that the strip shows has a ring.** Bulbs round what they are told, and report that. So a
  white may be 1 % off, and a colour a twentieth of the way from the middle of the wheel to its edge.

### Warm white

*Added on 30 December 2026.* Up to version 0.10.0, we had given the name Warm white to the second of
Home Assistant's whites. On a strip from 1801 to 6535 K, that was one of 3379 K. "This is the
correct temp for warm white", Sander said of 2000 K. So that is what it is now, here and
[on a new strip](0010-colour-temperature.md#what-a-new-strip-shows):

| The light | Its four whites |
|---|---|
| has whites that are warmer than 2000 K | Warmest white, **Warm white** of 2000 K, Cool white, Coolest white |
| has whites, and none of them is warmer | **Warm white**, which is its warmest one, Neutral white, Cool white, Coolest white |
| has to mix its whites | the same four, as colours |

- **On most lights, these are still the four of Home Assistant**, and only two of their names are
  others. Many lights begin at 2200 K. For these, a fixed 2000 K would be the same as the warmest
  white, and there would be two equal circles next to each other.
- **A light that begins at 501 mireds has nothing warmer.** That is 1996 K, and is there because
  lights count in whole mireds. So whites within 1 % of each other count as one.
- **It is always a temperature if the light has any.** So nothing has to be mixed, which every model
  of a bulb does in its own way.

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

## The pace of the effect

*Added on 27 December 2026.* How fast an effect is belongs to it as much as its palette does. But
the two families have different numbers for that. So the row right below the effect goes by what the
light has in its attribute `controls`:

| In `controls` | The effect | The row | Its slider |
|---|---|---|---|
| `seconds_per_spot` | is a native one | **Seconds per spot**. More is slower. | from 0.1 to 60, on [a logarithmic scale](#a-logarithmic-scale) |
| `speed` | is one of WLED's | **Speed**. For most of them, more is faster. | from 0 to 255, evenly |
| neither | is Solid, Spread, L-Fireworks, L-Solid Glitter or L-Solid Pattern Tri | is not there | |

- **No effect has both.** A test of the integration goes through all 148, and says which have none.
- **It is a row for one entity**, `number.shelf_seconds_per_spot` or `number.shelf_effect_speed`,
  with the limits, the steps and the unit of that. Without the entity, or while it is unavailable,
  there is no row. ADR 0021 says
  [how the card finds it](0021-a-card-without-dependencies.md#which-entities-belong-to-a-strip).
- **It stays while the strip is off.** The strip goes on with the same effect, and its pace can be
  changed before that.
- **If a light has no `controls`**, the name of its effect decides: `L-` means a speed.

### A thin slider

A second bar like the one for the brightness would look as if it was just as important. In a list of
entities, Home Assistant has a thin slider for a number, and that is what this one is like:

| In pixels | Home Assistant's slider for a number | The one for the pace |
|---|---|---|
| Line | 4 high, with round ends | the same |
| Handle | a circle of 16, with its middle at the value | the same |
| The filled part and the handle | the primary colour of the theme | the colour of the light, as in the bar for the brightness |
| The empty part | grey | the colour of the text, at a fifth of its strength |
| Where a finger can hit it | the line and the handle in 2026.2.3, and 32 high in 2026.12.3 | 40 high |

- **The empty part is grey** because a fifth of a yellow light cannot be seen on white in a line
  that is this thin.
- **It is one call of `number.set_value`**, when the finger lifts or the key is let go. Home
  Assistant's own does the same for a finger, but makes a call for every press of a key.
- **An arrow is one step** of the entity, and Page Up and Page Down are ten, as for the brightness.
- **The value is written as Home Assistant writes it**, with the unit of the entity. For that, the
  card asks for the attribute of the light with the same name. The state of the number itself would
  be "4.0 s", next to the "4 s/spot" of the tile.

### A logarithmic scale

60 seconds are 600 times as much as 0.1. On an even slider, all numbers up to 1 would share the
first 5 of 328 pixels. So here, the same way along the slider always makes the number so many times
larger. At a part `p` of the way, from 0 to 1, it is

```text
seconds = min · (max / min)^p = 0.1 · 600^p          p = ln(seconds / min) / ln(max / min)
```

and then the nearest number that the entity takes:

| Seconds per spot | Place on the slider | On an even one |
|---|---|---|
| 0.1 | 0 % | 0 % |
| 0.5 | 25 % | 1 % |
| 1 | 36 % | 2 % |
| 2.4 | 50 % | 4 % |
| 4 | 58 % | 7 % |
| 10 | 72 % | 17 % |
| 60 | 100 % | 100 % |

Up to 5 seconds, every tenth has a pixel of its own. At the right end, a pixel is more than a
second, and the arrow keys reach what is in between. An entity that begins at 0 or below gets an
even scale, because nothing is so many times larger than 0.

## How it was tried

In the frontends of 2026.12.3 and 2026.2.3, with simulated lights: with a mouse, the keyboard and a
finger in Chromium, and with a mouse and the keyboard in Firefox. The numbers above come from
Chromium. The pace was tried in the same way, on a strip whose entities have the name of the room in
only some of their IDs, and on one without a room. *(Amended on 30 December 2026: what our icons do
when a finger slips was only tested on
[the page that is made up](0021-a-card-without-dependencies.md#how-it-is-tested), and what Home
Assistant's own tile does then was looked up in Chromium, in both versions.)*

## Left open

- **What the speed is.** Some of WLED's effects use that slider for something else, such as the
  minutes that L-Sunrise takes. The attribute `controls` has WLED's word for it. But the row always
  says Speed, like the entity.
- **Other favourites.** Home Assistant lets people choose their own preset colours for a light. It
  does not tell a card about them, so ours always has the first eight.
- **Another release of Home Assistant** may change its tile. Nobody has promised these numbers, so
  somebody has to measure again then.
- **Safari, real lights and Google Cast**, as in
  [ADR 0021](0021-a-card-without-dependencies.md#left-open).
