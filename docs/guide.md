# Using FauxLed

Everything about FauxLed in Home Assistant, once it is [installed](../README.md#install). The
examples are for a strip called Shelf, whose light is `light.shelf`.

## Lights that work

Every light that Home Assistant can dim can be a pixel, whatever its make. Kinds can be mixed.

| Home Assistant says the light supports | What it shows |
|---|---|
| colour: `rgbww`, `rgbw`, `rgb`, `xy` or `hs` | the colours of the effect. White LEDs take over the white that is in a colour. |
| colour temperature only | whites as whites, colours by their lightness |
| brightness only | how light the effect is at that point |
| on and off only | nothing: it cannot be in a strip |

- **A light group counts as one light.** So three bulbs in one lamp can be one pixel.
- A light that is unavailable is left out, and joins in when it returns.
- A light that takes long to answer does not slow down the others.
- A strip can have any number of lights. Each of them makes it more expensive for the processor; see
  [Frame rate](#frame-rate).

So far, FauxLed has been tried on few real bulbs. [Benchmarks.md](../Benchmarks.md) has the frame
rates that they reach, and you can [add yours](#try-a-change-on-your-own-lights).

## Options

Choose **Configure** at the strip, in **Settings → Devices & services → FauxLed**:

- **Lights and their order.** Effects run from the first light to the last.
- **Calibrate a light**, which corrects one light at a time:

| Option | Default | Meaning |
|---|---|---|
| Brightness | 100 % | How bright this light gets compared with the rest of the strip |
| Fade between frames | on | Turn it off if the light flickers or lags behind. It then jumps from colour to colour in a [native effect](#native-effects), and from frame to frame while plain light changes. |

The [frame rate](#frame-rate) and the [delivery mode](#delivery-mode) are on the page of the strip.

## The light of the strip

A strip is a light like any other, with effects. Its dialog in Home Assistant offers what its lights
can do:

| The lights of the strip | Brightness, effects | Colour | Colour temperature |
|---|---|---|---|
| Colour and white, such as IKEA's KAJPLATS with colour: `color_temp` and a mode for colour, or `rgbww` | yes | yes | yes |
| Colour only: `rgb`, `rgbw`, `xy` or `hs` | yes | yes | no |
| White only: `color_temp` | yes | no | yes |
| Brightness only | yes | no | no |
| Several kinds | yes | if one light has it | if one light has it |

- **Brightness** is the level of the whole strip. Effects never change it.
- **Effect:** the list begins with **Solid**, which is plain light in one colour. Then come the six
  [native effects](#native-effects): **Aurora (native)**, **Aurora 2 (native)**, **Candle**,
  **Runner Dark**, **Runner Random** and **Runner Wave**. Two of them
  [had other names](#old-names-of-effects), and earlier versions
  [had more effects](#effects-of-earlier-versions).
- **Colour** is the first colour of the strip. It shows in Solid and in Candle, in Runner Random
  with the palette `Default`, and in an effect with one of the four palettes that are made of the
  strip's own colours, such as `* Color 1`.
- **Colour temperature** is [plain white light](#white-light).
- **Transition** is how long the change takes. Without one, changes take 0.75 seconds, as in WLED.
- **Switching on:** each light comes on first, then it gets its colour, and then it fades to its
  brightness. So all of them end up in the same colour, whatever they had before. For a moment, you
  can see what a light showed when it went off.
  [That order is on purpose](adr/0003-driving-real-lights.md#on-first): some bulbs lose a colour
  that they are sent while they are off.
- **Switching off** switches all lights of the strip off, and they stay off. A light that could not
  be reached, or that comes on by itself, is switched off again. One that you switch on in Home
  Assistant [stays on](#a-single-bulb).

After a restart the strip goes on where it was. While it is on, its lights belong to it: if you
change one of them by hand, it stays that way until the strip has something new to show on it, or
[you choose the same once more](#a-single-bulb).

| Attribute | Meaning |
|---|---|
| `effect`, `effect_list` | The effect, and those to choose from: Solid and the [native effects](#native-effects) |
| `color_temp_kelvin` | The temperature of [white light](#white-light), and nothing while the strip shows colours |
| `master_speed` | How fast time runs for the strip, 0.1–5 |
| `palette`, `palette_list` | The palette, and those to choose from |
| `colors` | The three colours of the strip, as in WLED. The first is that of the light. |
| `seconds_per_spot`, `direction`, `intensity` | How fast, where and how sharply a [native effect](#native-effects) runs |
| `softness`, `depth`, `width` | [What else some of these have](#softness-depth-and-width) |
| `controls` | [The controls that the effect has](#the-controls-of-an-effect), and what each of them is for |
| `members` | The lights of the strip in their order, each with its `entity_id` and its `name` |
| `playlist`, `playlist_entry` | [The playlist](#playlists) that plays, and the number of the entry that is on |
| `delivery_mode` | Whether the strip waits until its lights have answered: [`readback` or `send_only`](#delivery-mode). While a native effect is on, it is always `readback`. |

### Old names of effects

Up to version 0.8.0, two effects had other names:

| Before | Now |
|---|---|
| Runner | **Runner Wave** |
| Dark Runner | **Runner Dark** |

They look exactly as they did. **The old names still work, and always will**, wherever you choose an
effect: in every action, script, automation and scene, and in the entries of a playlist. "Runner"
shows Runner Wave. So do the codes that strips have saved, `FAUXLED_RUNNER` and
`FAUXLED_DARK_RUNNER`, and after the update, a strip goes on with what it was showing. You do not
have to change any of that. Only the list does not have the old names any more, and the strip never
says them.

**Whatever reads the effect needs the new name.** If a template, a condition or a trigger compares
the attribute `effect` with "Runner", it is silently never true again, because the strip now says
"Runner Wave". There is no error, and the log does not mention it. The same goes for cards that
compare it. Google Assistant takes the names from the list, so it only knows the new ones.

To find these places, search your automations, scripts, templates and dashboards for `effect`, and
write the new name there. A template that has both names is right before and after the update:

```jinja
{{ state_attr('light.shelf', 'effect') in ('Runner', 'Runner Wave') }}
```

### Effects of earlier versions

Up to version 0.6.0, there were 144 more effects: 134 of WLED's, whose names began with `L-`, and
ten more native ones. They are gone. A smart bulb answers too slowly for WLED's, which need a new
colour ten times a second. [removed-effects.md](removed-effects.md) says what the ten did, and
[wled-1d-effects.md](wled-1d-effects.md) has those of WLED.

**A strip that was showing one of them goes on with Solid**, in its first colour. It is on or off as
before, with the same brightness, and keeps its colours, its palette and its pace. In a playlist
that the strip was playing, Solid takes the place of such an effect for as long. The log says so
once, with the codes of the effects that are gone.

**An action that asks for one of them fails**, with "FauxLed has no effect called L-Rainbow", and
changes nothing. That goes for automations, scripts and scenes, for the entries of a playlist, and
for the names that WLED's effects had before the `L-`. To find these places, search your
automations, scripts, scenes, templates and dashboards for `effect`. Some controls went with the
effects, so search for these too:

| Gone | What to do instead |
|---|---|
| `fauxled.set_intensity`, `fauxled.set_custom_sliders`, `fauxled.set_checkboxes` | Leave them out: no effect has these controls any more. There is a number [Intensity](#intensity), but it means something else. |
| `speed` in `fauxled.set_speed` | Set [seconds per spot](#seconds-per-spot), or the `master_speed`. |
| `speed`, `custom1` to `custom3` and `check1` to `check3` in an entry of a playlist | `seconds_per_spot`, and the other fields [of an entry](#playlists) |
| `intensity` in an entry of a playlist | Leave it out, too. It is there again, but means [something else](#intensity). |
| The numbers "Effect speed" and "Effect intensity" | The number "Seconds per spot" |
| The attributes `speed`, `custom1` to `custom3`, `check1` to `check3`, `unsuitable_effects` and `unsuitable_reasons` | `seconds_per_spot`. All effects suit every strip now. The attribute `intensity` is [another one](#intensity). |

### White light

If the strip offers both colour and colour temperature, a temperature makes it plain white. It shows
Solid in that white, whatever was on before, and a playlist ends. As soon as you choose an effect or
a colour, the strip is back in colour. A warm evening, in a script or an automation:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    color_temp_kelvin: 2700
    brightness_pct: 40
```

- **A new strip is warm white, at 2000 K**, until you choose something else. If none of its lights
  is that warm, it has the warmest white that they have. Up to version 0.10.0, a new strip was
  orange, and one that you have already keeps its colour.
- **Each light shows the white in its own way.** One with whites of a temperature uses these, and
  one with colour only mixes the white as a colour. One that can only be dimmed gives its full
  light, at the brightness of the strip.
- **The range** goes from the warmest white of any light to the coldest. A light that cannot go as
  far shows the nearest white that it has, and the log says so once.
- **There is no fade between a colour and a temperature**, whatever the transition: a bulb has a
  mode for each, and would show other colours on the way. The brightness still fades, and so does
  one white to another.
- **An effect can be in a white too**, if its palette is `* Color 1`. Give both in one action, such
  as `effect: Aurora (native)` and `color_temp_kelvin: 4000`. Lights with colour then mix that white
  as a colour, and it can look warmer than their own white.
- **If no light has colour**, a temperature does not end the effect. It is the first colour of the
  effect then, as a colour is on other strips.

## The FauxLed card

FauxLed comes with a card for dashboards. It looks and works like Home Assistant's own for a light,
and also has all palettes, with the colours that are in them. The tile says what the strip is doing,
and has a slider for its brightness.

- **Tap the icon** to switch the strip on or off.
- **Hold the icon for half a second** to open the popup, which has everything else. A tap anywhere
  else on the tile opens it too.
- **On a keyboard**, that is the space bar or Enter to switch, and Shift+Enter or the menu key to
  open the popup.

There is nothing else to install. Edit a dashboard, choose **Add card**, search for FauxLed and
choose your strip. In YAML, that is:

```yaml
type: custom:fauxled-card
entity: light.shelf
```

Only the first of these options is needed:

| Option | Meaning |
|---|---|
| `entity` | The light of the strip |
| `name` | What to write on the tile instead of the name of the strip |
| `icon` | `bulb`, `spot` or `strip`. The card draws them itself, so it does not know the `mdi:` icons. |
| `palette_entity` | The list of palettes, if the card does not find it by itself |
| `direction_entity` | The same for the list of directions |
| `seconds_entity` | The same for the number of seconds per spot |

```yaml
type: custom:fauxled-card
entity: light.shelf
name: Bookcase
icon: strip
```

You will hardly ever need the last three. `select.shelf_palette` and `number.shelf_seconds_per_spot`
belong to `light.shelf`, and the card also finds them if you have renamed them, or if Home Assistant
has put the name of a room in front, as in `number.living_room_shelf_seconds_per_spot`.

This is in the popup, and all of it works with the keyboard too:

| Part | What it does | Keys |
|---|---|---|
| The button at the top | Switches the strip on and off | Space, Enter |
| Four dots | The first one switches the strip as well. The others choose what is above them: the brightness, the colour or the colour temperature. The popup begins with what the strip is showing. | Space, Enter |
| Brightness | One command when you let go, on the tile as well. At the very left, the strip switches off. | Arrows for 1 %, Page Up and Page Down for 10 %, Home, End |
| Colour | The first colour of the strip, on a wheel. It follows your finger, twice a second. | Left and right, or Page Up and Page Down, for another hue. Up and down, or Home and End, for less or more white in it |
| Colour temperature | [White light](#white-light), from the warmest to the coolest that the lights have. It follows your finger too. | Arrows for 50 K, Page Up and Page Down for 500 K, Home, End |
| Eight preset colours | Four whites, with [Warm white](#the-preset-colours) among them, and four colours. The one that the strip shows has a ring. | Space, Enter |
| Effect | All effects, in the order of the list | Up and down, Home, End, the first letters of a name, and then Enter |
| Seconds per spot | How fast a [native effect](#native-effects) is, in [seconds per spot](#seconds-per-spot). A higher number is slower. One command when you let go. It is not there in Solid. | Arrows for 0.1 seconds, Page Up and Page Down for 1 second, Home, End |
| Palette | All palettes. The colours of the one that is on are larger, and also there while the list is closed. The four that are made of the strip's own colours, such as `* Color 1`, show those that it has now. | The same |
| Bulbs | [A row for each light of the strip](#a-single-bulb): a lightbulb that switches it on and off, its name, which opens its own dialog, and a slider for its own brightness | On the lightbulb and the name, Space or Enter for a tap, and Shift+Enter for a long press. On the slider, the same as for the brightness |
| Direction | Where a [native effect](#native-effects) runs. It is only there if the effect has a direction. | The same as for the palette |

A tap on Effect, Palette or Direction opens its list, and another one closes it. What your lights
cannot show is not there, such as the dot for the colour on white lights. If the effect does not use
the colour or the palette, the popup says so. All other controls are on
[the page of the strip](#the-controls-of-an-effect).

The slider for the seconds has a
[logarithmic scale](adr/0022-a-card-like-home-assistants-own.md#a-logarithmic-scale): 0.1 is at its
left end, 2.4 in the middle and 60 at its right end. So a short time can be chosen as exactly as a
long one.

- **After an update of FauxLed**, and after you have added your first strip, reload the dashboard.
  If your Home Assistant is older than 2026.11, do it twice.
- **On a Google Cast device**, a dashboard only has the cards that are in its resources. So add
  `/api/fauxled/fauxled-card.js` there, as a **JavaScript module**: **Settings → Dashboards**, and
  then **Resources** in the menu at the top right. We have not tried that.
- **For a card or a template of your own**, the list of palettes has the attribute `gradients`, with
  the colours of every palette. [What is in it](adr/0021-a-card-without-dependencies.md#what-the-strip-tells-the-card)

So far, the card has only been tried on simulated lights, in Chromium and Firefox, and not in
Safari.

### A single bulb

Every bulb can have a look of its own. The popup has a row for each of them, below **Bulbs**:

- **Tap its lightbulb** to switch the bulb on or off.
- **Tap its name** to open Home Assistant's own dialog for this light, with its brightness, its
  colour and its colour temperature. When you close it, the popup is there again, for the next bulb.
- **Hold the lightbulb or the name for half a second** to open that dialog too.

These are the parts of a row:

| Part | What it shows | A tap | A long press |
|---|---|---|---|
| The lightbulb | Whether the bulb is on. Then it has the bulb's own colour, and else it is grey. | switches the bulb on or off | opens the dialog at any time |
| The name | Which bulb it is. | opens the dialog | the same |
| The slider | The brightness of the bulb, in its own colour | sets the brightness | the same as a tap |

- **The lightbulb and the name always work**, also while an effect is playing. An effect then takes
  the bulb back with one of its next commands, so what you set only stays while the strip shows
  Solid or is off — the effect has the last word on what a bulb shows.
- **On a keyboard**, a tap is the space bar or Enter, and a long press is Shift+Enter or the menu
  key.
- **A bulb comes on as bright as it was last.** After Runner Dark and Runner Random, that can be so
  faint that you hardly see it: they dim a bulb as far as it goes before they switch it off. Its
  slider makes it brighter.
- **If your finger slips away** from the lightbulb or the name before you lift it, nothing happens.
- **The slider never opens anything**, also if your finger slips onto the name. It sends one command
  when you let go. At its very left, the bulb switches off.
- **If Home Assistant cannot reach a bulb**, its lightbulb is pale, and neither a tap on it nor the
  slider does anything. The dialog still opens.

All three tell only this one light something, with `light.toggle` or `light.turn_on`, and the strip
is told nothing. How long that lasts depends on what the strip is doing:

| The strip | The bulb |
|---|---|
| is off, or shows Solid | keeps the brightness, the colour and the white that you have set, and stays on or off as you have switched it |
| starts an effect | becomes a part of it, whatever you have set |
| runs an effect that is made of light, which are Candle and the auroras | goes back to the effect with one of its next commands |
| runs Runner Wave, in which only colours change | keeps its brightness, and goes on in the colours of the effect. If you have switched it off, it comes on again. |
| runs Runner Dark or Runner Random, in which most lights are off | stays as you have set it until the spot has come by. If you switch on a dark one, it is dark again after that. |

**That goes for whatever Home Assistant does**: its app, its dashboards, a scene, an automation or
your voice, for the bulb itself or for its whole room. A switch on the wall, a remote that works
without Home Assistant, or the app of a bridge is something else. FauxLed cannot tell it from a bulb
that makes a mistake. So if the strip has been switched off, a bulb that you switch on with one of
these goes off again. In Solid, a bulb that you change with one of them right after the strip was
changed goes back to what the strip has told it. Later on, it stays as it is.

In Solid, the strip tells its bulbs only what you change there. Another brightness of the strip is
for all bulbs, but each keeps its own colour. Another colour is for all of them too, but each keeps
its own brightness. Both also switch on a bulb that you have switched off.

**To make all bulbs the same again, choose the colour of the strip once more**, such as the preset
with the ring. All bulbs are told that, even if the strip has it already. The same goes for its
white and for its brightness. To bring back both the colour and the brightness, switch the strip off
and on. They are also the same again after an effect, after a restart of Home Assistant and after a
change of the [delivery mode](#delivery-mode), because nothing remembers what you have set by hand.

If a bulb should always be darker than the others, use its [calibration](#options) instead.
[Why it works like this](adr/0023-per-bulb-control.md#who-has-the-last-word)

### The preset colours

These are the colours that Home Assistant's own dialog begins with, and Warm white. If you have
chosen others there, the card does not know of them. A tap on one calls `light.turn_on` with this:

| Preset | Lights with whites of their own | Lights that have to mix them |
|---|---|---|
| Warmest white | `color_temp_kelvin` 1801 | none |
| Warm white | `color_temp_kelvin` 2000 | `rgb_color` [255, 137, 14] |
| Neutral white | none | `rgb_color` [255, 193, 141] |
| Cool white | `color_temp_kelvin` 4957 | `rgb_color` [255, 228, 206] |
| Coolest white | `color_temp_kelvin` 6535 | `rgb_color` [255, 254, 250] |
| Light blue | `rgb_color` [127, 172, 255] | the same |
| Lavender | `rgb_color` [215, 150, 255] | the same |
| Pink | `rgb_color` [255, 158, 243] | the same |
| Coral | `rgb_color` [255, 110, 84] | the same |

**Warm white is 2000 K**, or the nearest that your lights have. [A new strip](#white-light) begins
with it. The other kelvins are those of a strip that goes from 1801 to 6535 K. On yours, they go in
the same even steps from its warmest to its coolest white. Many lights have nothing that is warmer
than 2000 K. On these, Warm white is the warmest one, and Neutral white follows, as on lights that
have to mix them. Lights without colours only have the four whites.

## The controls of an effect

An effect uses some of the controls, and leaves the others alone. The attribute `controls` tells
which, and what each of them is for. For Runner Wave, that is:

| Control | What it is for |
|---|---|
| `palette` | The colors of the wave |
| `seconds_per_spot` | How long a color takes to the next lamp |
| `direction` | Where the wave runs |
| `intensity` | How sharply the colors change |

The controls are also on the page of the strip, in **Settings → Devices & services → FauxLed**. They
can go on a dashboard and into automations like any other entity:

| Entity | Control |
|---|---|
| Master speed | `master_speed` |
| Palette | `palette` |
| Seconds per spot | `seconds_per_spot`, for [native effects](#native-effects) only |
| Direction | `direction`, for native effects only |
| Intensity | `intensity`, for native effects only |
| Softness, Depth, Width | `softness`, `depth` and `width`, [for some of them](#softness-depth-and-width) |

The first colour is that of the light, and `fauxled.set_colors` sets all three. The page of the
strip also has the [frame rate](#frame-rate) and the [delivery mode](#delivery-mode).

## Native effects

A LED strip shows a new colour for every light many times a second. A smart bulb often needs half a
second to answer, so it would miss most of them. **A native effect is made of fades instead.** It
goes on in ticks, of one second each to begin with. In every tick, FauxLed tells each light a
colour, a brightness or both, and how long to take. The light does the rest by itself, and gets
there just when the next tick begins. So it moves all the time, with one command a second. There are
six:

| Effect | What you see | Its controls |
|---|---|---|
| **Aurora (native)** | Soft swells of light drift along the strip and fade away, like northern lights. | palette, seconds per spot, direction, intensity, softness, depth, width |
| **Aurora 2 (native)** | The same, but livelier and in other colours | the same |
| **Candle** | The whole strip flickers like the light of a flame, or every light like a candle of its own. | the first two colours, seconds per spot, intensity, width |
| **Runner Dark** | One spot of light runs along the strip, and all other lights are off. Every spot has the next colour of the palette. | palette, seconds per spot, direction, intensity |
| **Runner Random** | The same, but every light that the spot comes to [draws its colour by chance](#colours-by-chance). | the first two colours, palette, seconds per spot, direction, intensity |
| **Runner Wave** | A wave of colours runs along the strip. Every light does what the one before it did, and none changes its brightness. | palette, seconds per spot, direction, intensity |

- **With the palette `Default`**, each has colours that suit it: the three runners a rainbow, and
  the auroras WLED's palettes Aurora and Aurora 2. Runner Random takes
  [the colours of the strip](#colours-by-chance) instead, once you have chosen any.
- **The runners take six colours from their palette**, which are equally far apart. In a rainbow,
  these are red, yellow, green, cyan, blue and magenta. All of them are shown as bright as the strip
  is, also where the palette is dark, and black gaps are left out.
- **In Runner Dark, a spot keeps its colour on its way. In Runner Random, it draws one at every
  light.** From the center outward or from the ends inward, each half of the strip has a spot of its
  own, and both have the same colour at any time. The lights that the spot has left are really off,
  but the strip itself stays on.
- **Candle has no palette.** The flame has the first colour of the strip. When it ducks, it goes
  towards the second one, unless that is black.
- **An effect comes to the lights one by one.** In its first tick there is only one light that takes
  part, in the second one there are two, and so on. The others stay as they were until then, and are
  not dark yet in Runner Dark and Runner Random either.

They are FauxLed's own. The two auroras have " (native)" behind their names because WLED has an
effect called Aurora, which [earlier versions](#effects-of-earlier-versions) had too. The colours of
Runner Wave were sent to five of IKEA's KAJPLATS bulbs by hand, one second per spot, and that was
completely smooth. Since then, versions 0.7.0 and 0.8.0 have run on them. **Runner Random is newer,
and has only been tried on simulated lights.** How well another bulb fades, and which colours it
shows on the way, is up to its maker.

A calm wave from the middle to both ends, for a script or an automation:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: Runner Wave
    brightness_pct: 60
- action: fauxled.set_palette
  target:
    entity_id: light.shelf
  data:
    palette: Sunset
- action: number.set_value
  target:
    entity_id: number.shelf_seconds_per_spot
  data:
    value: 10
- action: select.select_option
  target:
    entity_id: select.shelf_direction
  data:
    option: center_out
```

### Colours by chance

In **Runner Random**, every light that the spot comes to draws its colour by chance. What it can
draw is up to the palette:

| Palette | What a light draws |
|---|---|
| Any one that you choose, such as Rainbow | One of its six colours |
| One that has only two colours, such as Christmas or `* Colors 1&2` | The one that the light before it did not have, so they take turns |
| `Default` | The first or the second colour of the strip. These do not take turns. |

- **Two lights in a row can have the same colour**, unless there are only two colours that take
  turns. Chance does not look at what the last light had.
- **Where two colours take turns, a light can have the same one every time.** That is so if the
  strip has an even number of lights, for example, or if the spot runs back and forth.
- **The first colour is the one that you pick for the strip**, also if that is a white, and
  `fauxled.set_colors` sets the second one too. Black is never drawn. So as long as the second
  colour is black, which it is on a new strip, all lights have the first one.
- **As long as you have not chosen any colour at all, `Default` is a rainbow**, as in the other
  runners. A strip cannot tell whether you have chosen the colours that it began with. So it is also
  a rainbow with [warm white of 2000 K](#white-light), and with the orange of a strip from before,
  which is `[255, 160, 0]`. Take the palette `* Color 1` to have just that one on all lights.
- **Each time that the effect begins, it draws the same colours again.** Another strip draws others.

Red and blue by chance:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: Runner Random
    rgb_color: [255, 0, 0]
- action: fauxled.set_colors
  target:
    entity_id: light.shelf
  data:
    color2: [0, 0, 255]
- action: fauxled.set_palette
  target:
    entity_id: light.shelf
  data:
    palette: Default
```

### Christmas

Next to WLED's 73 palettes, there is one of FauxLed's own: **Christmas**, in green and red. It is
the last one in the list. In Runner Wave, the lights are red and green in turns, and all of them
change in every tick. In Runner Random, a spot is red at one light and green at the next. In Runner
Dark, a red spot and a green one take turns:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: Runner Dark
- action: fauxled.set_palette
  target:
    entity_id: light.shelf
  data:
    palette: Christmas
```

In Runner Wave, a light may pass yellow on its way from red to green, because yellow lies between
the two. With a higher [intensity](#intensity), that takes less time.

### Seconds per spot

The number **Seconds per spot** is how long a tick lasts, and so how long a colour takes from one
light to the next. It is on the page of the strip, and in the popup of
[the card](#the-fauxled-card). It goes from 0.1 to 60 in tenths, and starts at 1: along five lights,
a colour then takes five seconds. Change it whenever you like. Everything stays where it is, and
goes on at the new pace. The master speed counts too: at 2, a tick is half as long.

**What you set is what you get.** At 0.5, every light changes its colour every half a second, also
if it takes longer than that to answer. FauxLed does not wait for the answer. There are two limits:

- **No tick is shorter than half a second**, or something could [flash too often](#flashing). So
  with 0.1 to 0.4, you get 0.5 too.
- **A tick lasts a whole number of tenths.** One second at a master speed of 1.5 makes 0.7.

So it is up to you how much your lights have to do:

| Lights | Commands a second, at 0.5 s | At 1 s | At 2 s |
|---|---|---|---|
| 1 | 2 | 1 | 0.5 |
| 5 | 10 | 5 | 2.5 |
| 10 | 20 | 10 | 5 |
| 20 | 40 | 20 | 10 |
| 50 | 100 | 50 | 25 |

That is the most that there can be in the other effects. Runner Dark and Runner Random need five in
a tick for the whole strip, however long it is, or ten if they have two spots.

**Not every network of bulbs can carry that many.** If yours cannot, the effect keeps its pace, but
now and then a light misses a tick. The strip can also be up to two seconds behind then, so what you
change shows later. The sensor ["Fades on time"](#do-the-lights-keep-up) says how many ticks were
missed. If these are many, choose more seconds per spot. The five bulbs in
[Benchmarks.md](../Benchmarks.md) have carried 7.5 commands a second, each with a colour and a
brightness. Nobody has tried yet whether they can carry the ten that they would get at 0.5.

### Intensity

The number **Intensity** is how sharply the lights change, from 0 to 255. At 0, where it starts, a
light fades for the whole tick. So it never stands still, and a wave glides. With more of it, a
light gets there sooner, and rests until the next tick. At 255 it takes 0.3 seconds. This is how
long a fade is on a bulb that counts in tenths of a second:

| Intensity | In a tick of 0.5 s | In a tick of 1 s | In a tick of 2.5 s | What it looks like |
|---|---|---|---|---|
| 0 | 0.5 s | 1.0 s | 2.5 s | A glide |
| 64 | 0.4 s | 0.8 s | 1.9 s | A glide that hesitates |
| 128 | 0.3 s | 0.6 s | 1.3 s | Soft steps |
| 192 | 0.3 s | 0.4 s | 0.8 s | Steps |
| 255 | 0.3 s | 0.3 s | 0.3 s | A snap with a soft edge, and then a rest |

**In Candle, it also is how much the flame flickers.** At 0, it burns calmly, and loses a fifth of
its light at most. At 255, it can lose more than two thirds of it, and goes more than half of the
way to the second colour.

### Direction

| Direction | In actions | Where the effect runs |
|---|---|---|
| Forward | `forward` | From the first light to the last. It starts with this one. |
| Backward | `backward` | From the last light to the first |
| From the center outward | `center_out` | From the middle to both ends |
| From the ends inward | `edges_in` | From both ends to the middle |
| Back and forth | `back_and_forth` | To one end and back again |

The auroras do not go back and forth, and run forward then. Candle has no direction. In Runner Dark,
the spot turns round at the ends of the strip, and has the next colour on its way back. In Runner
Random, every light draws its colour on the way back too.

### Softness, depth and width

| Number | From … to | At first | What it does |
|---|---|---|---|
| Softness | 0 to 100 % | 100 % | For how much of the time between two crests a light changes. With less of it, a light keeps what it shows for longer, and then changes more quickly. |
| Depth | 0 to 100 % | 80 % | How much of the light is missing between two crests |
| Width | 0 to 100 spots | 0 | In the auroras, how many lights a swell covers. With 0, its narrowest swell is five spots wide. In Candle, how many lights share a flame. With 0 it is all of them, and with 1 each has its own. |

- **They are unavailable while an effect is on that has no use for them.** Softness and Depth are
  for the auroras, and Width is for these and for Candle. So choose the effect first in an
  automation. An action that comes earlier changes nothing, and there is no error. An entry of a
  [playlist](#playlists) can have all of them.
- **Less than 50 % of softness makes no difference**, because a swell would jump from tick to tick
  then.

### Do the lights keep up?

The sensor **Fades on time** says how many of the last hundred fades began when they should, or no
more than a tenth of a second later. It also has these attributes:

| Attribute | Meaning |
|---|---|
| `seconds_per_spot` | How long a tick really lasts: your number, divided by the master speed, but [at least 0.5](#seconds-per-spot) |
| `transition` | For how many seconds of it a light fades, which follows from the [intensity](#intensity) |
| `commands_per_second` | How many commands there can be for all lights together: one for each light and tick. A light that shows what it has to show already gets none, and one that has to come on gets three. |
| `commands_per_second_measured` | How many there really were in the last minute, or since something was changed |
| `ticks_skipped` | How many ticks the lights have missed, because they answered nothing any more or had refused a command |

A slow answer alone makes nothing late, because nobody waits for it. A light gets no more commands
once it has not answered three of them. As soon as it answers one, it is back in step with the next
tick at the latest. What it has missed is not made up for, and the others do not wait for it. If
`ticks_skipped` goes on growing, choose more seconds per spot.

### What else is different

- **A new colour, palette, direction or brightness shows with the next tick**, and the lights take
  as long for it as for anything else in a tick. If the next one is more than 1.5 seconds away, they
  set out for it at once. Then they take the transition that was asked for, or 0.75 seconds, but
  never more than ten. Switching the strip off does not wait for the next tick either.
- **The [frame rate](#frame-rate), the [delivery mode](#delivery-mode) and the sensor "Tick rate"
  are unavailable** while a native effect is on. It has no frames, and never waits until a light has
  answered. An action that sets one of them does nothing then. Afterwards, they are as they were.
- **Dark lights glow a little** in the auroras. They go down to their lowest brightness, and never
  switch off.
- **In Runner Dark and Runner Random, dark lights are off.** Many bulbs cannot fade until they are
  off. So a light fades to its lowest brightness while the next one gets light, and is switched off
  with the next tick, or after its fade if that is sooner by more than 1.5 seconds. In Home
  Assistant, it is off then like any other light, and an automation can notice that. When the next
  spot comes, the light has to come on, get its colour and then its brightness, and to answer each
  of these. If that takes longer than a tick, the spot shows late. So if your bulbs take half a
  second to answer, set at least one second per spot.
- **A light that cannot fade goes in steps**, as many as it can follow: ten a second at most, and
  just one for each tick if it answers slowly. So does a light for which you have turned off
  [**Fade between frames**](#options). To go dark, both just switch off.
- **With the palette `* Random Cycle`**, the runners have six new colours in every round. In Runner
  Random, that is after every six ticks. The auroras keep those that they began with.

## Services

Home Assistant's user interface calls services actions. FauxLed's own all need a strip as their
target. They change what it shows, but never switch it on or off.

| Service | Fields | What it does |
|---|---|---|
| `fauxled.set_effect` | `effect` | Shows another effect |
| `fauxled.next_effect` | | Shows the effect that follows in the list, or the next entry of a playlist |
| `fauxled.previous_effect` | | Shows the effect before in the list, or the entry before in a playlist |
| `fauxled.set_speed` | `master_speed` 0.1–5 | Changes how fast time runs for the strip, without a jump or a restart |
| `fauxled.set_palette` | `palette`: a name, or its number | Changes the palette |
| `fauxled.set_colors` | `color1`, `color2` and `color3`, or some of them | Changes the colours. The first is that of Solid. The palettes `* Color 1`, `* Colors 1&2`, `* Color Gradient` and `* Colors Only` are made of them. Candle and [Runner Random](#colours-by-chance) use the first two. |
| `fauxled.start_playlist` | `entries`, `repeat`, `transition` | Shows effects one after another, [see below](#playlists) |
| `fauxled.stop_playlist` | | Stays on the entry that is on |
| `fauxled.self_test` | `effects`, `duration` | Tests the strip, [see below](#self-test) |

Capitals do not matter in the names of effects and palettes, and [old names](#old-names-of-effects)
of effects work too.

An evening light, as a complete automation:

```yaml
alias: Calm colours after sunset
triggers:
  - trigger: sun
    event: sunset
actions:
  - action: light.turn_on
    target:
      entity_id: light.shelf
    data:
      effect: Aurora (native)
      brightness_pct: 40
  - action: fauxled.set_palette
    target:
      entity_id: light.shelf
    data:
      palette: Sunset
```

Half speed for whatever is playing, for example in a script:

```yaml
- action: fauxled.set_speed
  target:
    entity_id: light.shelf
  data:
    master_speed: 0.5
```

Red and blue that run along the strip, instead of a palette with many colours:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: Runner Wave
    rgb_color: [255, 0, 0]
- action: fauxled.set_colors
  target:
    entity_id: light.shelf
  data:
    color2: [0, 0, 255]
- action: fauxled.set_palette
  target:
    entity_id: light.shelf
  data:
    palette: "* Colors 1&2"
```

### Light that changes for minutes

Plain light can take its time: the transition may be up to 6553 seconds. A wake-up light that takes
half an hour:

```yaml
alias: Wake up with warm light
triggers:
  - trigger: time
    at: "06:30:00"
actions:
  - action: light.turn_on
    target:
      entity_id: light.shelf
    data:
      color_temp_kelvin: 2700
      brightness_pct: 100
      transition: 1800
```

The brightness changes evenly all the time, and so does a white that gets warmer or cooler. **From
one colour to another, it does not** if that takes a minute or longer: the colour stays as it is for
most of the time, and hurries at the end.

### Playlists

A playlist shows effects one after another, each for a while and with controls of its own:

```yaml
alias: An evening in three parts
triggers:
  - trigger: sun
    event: sunset
actions:
  - action: fauxled.start_playlist
    target:
      entity_id: light.shelf
    data:
      entries:
        - effect: Runner Wave
          palette: Sunset
          seconds_per_spot: 10
          duration: "01:30:00"
        - effect: Aurora (native)
          palette: Ocean
          duration:
            minutes: 45
        - effect: Solid
          color1: [255, 120, 20]
      repeat: 1
      transition: 20
  - action: light.turn_on
    target:
      entity_id: light.shelf
    data:
      brightness_pct: 50
```

| Field | Default | Meaning |
|---|---|---|
| `entries` | | From 1 to 100 entries |
| `repeat` | 0 | How often to play the list. 0 is without end. |
| `transition` | 0.75 | How many seconds one entry takes to fade over to the next, but never longer than that one lasts |

| Field of an entry | Default | Meaning |
|---|---|---|
| `effect` | | The name of the effect |
| `duration` | 10 | From a second to a day: seconds, `"hh:mm:ss"`, or hours, minutes and seconds |
| `palette`, `color1` to `color3` | `Default`, [warm white](#white-light), black and black | As in the services |
| `seconds_per_spot`, `direction`, `intensity` | 1, `forward` and 0 | The pace, the direction and the [intensity](#intensity) of a [native effect](#native-effects) |
| `softness`, `depth`, `width` | 100, 80 and 0 | [The other controls](#softness-depth-and-width) of the auroras and of Candle |

- After the last round, the strip stays on the last entry.
- `fauxled.next_effect` and `fauxled.previous_effect` go through the entries.
- **Choosing an effect ends the playlist**, even if it is the one that is on. So does a scene with
  the strip in it, and [plain white light](#white-light). Another colour, palette or pace holds
  until the next entry.
- While the strip is off, the playlist waits. After a restart, it goes on where it was.
- If two entries in a row have the same effect, it goes on, and only its controls change.
- To keep a playlist for later, put the action into a script.

## Self-test

The self-test plays every effect for two seconds, and then goes on with what the strip was doing. It
takes about fourteen seconds, and a little longer if the lights answer slowly. Solid goes from
colour to colour meanwhile, or there would be nothing to measure. Two seconds are enough to see
whether every light answers. To see how an effect looks, choose a longer `duration`. Switching the
strip on or off stops the test.

```yaml
- action: fauxled.self_test
  target:
    entity_id: light.shelf
```

| Field | Default | Meaning |
|---|---|---|
| `effects` | all | The names of the effects to play |
| `duration` | 2 | How long to play each of them, from a second to a day: seconds, `"hh:mm:ss"`, or hours, minutes and seconds |

A light passes if it could be reached, answered during every effect and refused nothing. For each
light, the response tells which effects it failed, how many frames were sent, skipped and dropped,
how many commands Home Assistant accepted, how many the light answered and how many failed, the
usual and the highest latency, and whether it can show all colours. The last report is also in the
diagnostics. In the delivery mode Send only, nobody waits for the lights, and some of this
[means something else](#what-the-numbers-mean).

**How fast are your lights?** Play Solid for a minute. What a light `answered`, divided by the
`seconds`, is its [framerate](../Benchmarks.md#what-the-framerate-is):

```yaml
- action: fauxled.self_test
  target:
    entity_id: light.shelf
  data:
    effects:
      - Solid
    duration: 60
```

## Sensors and diagnostics

Each strip has six diagnostic sensors, which are updated every 30 seconds:

| Sensor | Meaning |
|---|---|
| Frames sent | Commands to all lights together |
| Frames skipped | Not sent because nothing had changed for the light. While plain light stands still, nothing is counted. |
| Frames dropped | Not sent because the light was still busy. Normal for a slow light. |
| Tick rate | Frames a second that there really were. While the strip is on, it should be the [frame rate](#frame-rate). A native effect has none. |
| Fades on time | How well the lights keep up with a [native effect](#do-the-lights-keep-up). It is unavailable while none is on. |
| Highest latency | The longest that a light took to answer lately, which does not slow down a native effect. Its attribute `lights` has the usual latency of each light. In Send only, it is [something else](#what-the-numbers-mean), and the attribute `delivery_mode` says so. |

**Download diagnostics**, in the menu of the strip, gives a file for bug reports. It leaves out the
names of the strip and its lights. For each light, `corrected` says how often it has shown something
else than it was told, and was told again.

## Frame rate

**Most lights need no frames.** In Solid, a light that can fade gets one command for another colour
or white and one for another brightness, fades there by itself, and hears nothing more until
something changes again. If both change together, it fades to the colour first and then to the
brightness, each in half of the time. Some bulbs
[can only fade one of the two](adr/0003-driving-real-lights.md#a-colour-and-a-brightness-at-once),
and would keep another colour.

Solid is drawn ten times a second for a light that cannot do that: one that cannot fade, or for
which you have turned off [**Fade between frames**](#options). So it is for all lights if a change
takes longer than ten seconds, because nobody knows whether they can fade for so long, and in the
[self-test](#self-test). Then every light gets one command after another until the change is over,
and fades from one to the next if it can.

The slider **Frame rate** on the page of the strip sets how many frames a second there are, from one
up to sixty. It works at once and without a jump, and stays as it is after a restart. It is
unavailable while a native effect is on, because that has no frames.

Ten is the usual setting, and the one the figures below are for. The part above ten is for tests:
the bench sets the slider to its highest for its run. Few lights answer that fast. In Readback a
light that answers slowly simply gets fewer frames, so asking for more costs nothing at the
lights; the work of drawing grows with the frame rate, about six times as much at sixty as at ten,
which has not been measured.

Fewer frames mean less work. This is how much of one processor core eight lights took on
[our computer](adr/0008-frame-rate-and-load.md#how-it-was-measured), with all of Home Assistant,
while each of them had another colour in every frame:

| Frames a second | 10 | 5 | 2 | 1 |
|---|---|---|---|---|
| Share of a core | 4.8 % | 2.4 % | 0.9 % | 0.5 % |

Leave it at ten, unless one of these is true:

- **The server cannot keep up.** The sensor "Tick rate" then stays below the frame rate, or Home
  Assistant reacts late while the strip is on.
- **The strip is long, or there are several.** 16 lights at five frames a second cost less than
  eight lights at ten.
- **Other devices in the same Zigbee or Z-Wave network react late** while the strip is on. FauxLed
  sends fewer commands to a light that answers slowly, but cannot see how busy the network is.

Try five first. At one or two, a short change has only a few steps. A strip also obeys its controls
with the next frame: at one frame a second, that is up to a second later.

## Delivery mode

While plain light changes, a light gets one command at a time. The list **Delivery mode** on the
page of the strip says when it gets the next one. That matters most for a light that
[needs frames](#frame-rate):

| Mode | When a light gets its next command | Good for |
|---|---|---|
| **Readback**, the usual one | once it has answered the last one | Every day. A slow light gets fewer frames, and so it keeps up. |
| **Send only** | once Home Assistant has accepted the last one | Experiments, such as finding out what the waiting costs, and lights that show a command long before they report it |

In both, a frame that comes in between is dropped, and never kept for later. In Readback, a light
has answered when Home Assistant's call returns. If that is at once, Home Assistant has only handed
the command over. Then the light has answered when it reports a state, and gets a second for that.

In both, a light that is off has to say that it is on before it gets a colour. In Send only, that is
given up on after a second. And in both, FauxLed looks at what a light reports once its fade is
over. If that is not what it was told, it is told again, up to five times.

- **In Send only, nobody notices if a light falls behind.** It gets up to a command per frame,
  whether it can carry them out or not. It may then do so much later, or lose some, and all numbers
  still look perfect. To find out, switch the strip off: a light that goes on changing has fallen
  behind. A lower [frame rate](#frame-rate) helps, and so does Readback.
- **Often, both are the same.** Matter, Hue, ZHA, Z-Wave JS and WiZ wait for an answer before Home
  Assistant's call returns, whatever FauxLed does. A light that is slow there is as slow in Send
  only. ESPHome and MQTT, and so Zigbee2MQTT, only hand a command over. There, Send only is faster
  if a light takes long to report.
- **You can change it at any time**, also while the light changes, and it stays that way after a
  restart. The lights go to where the strip is by then: their colour at once, and their brightness
  in 0.75 seconds. Back in Readback, that begins up to a second later, so that late reports do not
  count as answers to new commands. During a self-test, it cannot be changed.
- **For [native effects](#native-effects), it makes no difference**, because they never wait for an
  answer. While one is on, the list is unavailable.

### What the numbers mean

A strip only knows what it has waited for:

| | In Readback | In Send only |
|---|---|---|
| Sensor "Highest latency", and the latencies in the self-test and the diagnostics | how long the light took to answer | how long Home Assistant took to accept the command. 0 ms says nothing about the light. |
| Sensor "Frames dropped" | The light had not answered yet. | Home Assistant had not accepted the command before yet. 0 does not mean that the light keeps up. |
| `accepted` in the self-test and the diagnostics | commands that Home Assistant accepted without an error | the same |
| `answered` | commands that the light answered | In the self-test, it is `null`: nobody knows. The diagnostics keep the number from Readback. |
| A light passes the self-test if it could be reached and… | it answered during every effect and refused nothing. | Home Assistant accepted a command for it during every effect and refused none. |

The latencies begin again when you change the mode. So the sensor says nothing for up to 30 seconds,
until it has measured something in the new one.

**To compare both modes**, have the self-test play Solid for a minute in each of them, and
divide `accepted` by the `seconds`. In Send only, that is how many commands for a light Home
Assistant accepts in a second:

```yaml
- action: select.select_option
  target:
    entity_id: select.shelf_delivery_mode
  data:
    option: send_only
- action: fauxled.self_test
  target:
    entity_id: light.shelf
  data:
    effects:
      - Solid
    duration: 60
- action: select.select_option
  target:
    entity_id: select.shelf_delivery_mode
  data:
    option: readback
```

## Keep the lights out of the history

While the light of a strip changes, Home Assistant stores every change of every light, and every
command to it as well. In [our measurement](adr/0008-frame-rate-and-load.md#what-it-costs), eight
lights that had another colour in every frame filled the database with 2.3 GB a day, and nearly
doubled the load on the processor. A [native effect](#native-effects) causes far less: at its usual
pace, eight lights get eight commands a second, where those eight got eighty. But it may run all
day, and Home Assistant keeps ten days of that. So exclude both in `configuration.yaml`, and restart
Home Assistant:

```yaml
recorder:
  exclude:
    entities:
      - light.shelf_left
      - light.shelf_middle
      - light.shelf_right
    event_types:
      - call_service
```

If you already have a `recorder:` section, add to that one. The strip's own light can stay: it
changes only when you change it, or when a [playlist](#playlists) goes on.

The last two lines have a price: the logbook no longer says which action changed something, for all
of Home Assistant. If you want to keep that, leave them out. In our measurement, the database then
still grew by 1 GB a day.

## Flashing

More than three flashes a second **may trigger seizures in people with photosensitive epilepsy**. No
effect goes beyond that, whatever its settings are. A light, or the strip as a whole, gets brighter
and darker again at most once in a tick, and [no tick](#seconds-per-spot) is shorter than half a
second. So there are three flashes in a second at most. At the pace that an effect starts with, it
is two at most. A playlist cannot flash by itself, since each of its entries lasts at least a
second, and neither does the self-test.

An automation or a script can still make a strip flash, if it switches or changes it again and again
within a second. FauxLed does not stop it.

## Limitations

- FauxLed has run its [native effects](#native-effects) on five real bulbs in versions 0.7.0 and
  0.8.0. Runner Random is newer than that, and has only been tried on simulated lights.
- **Some bulbs can only fade one thing at a time**, their colour or their brightness. [Plain light
  takes that into account.](adr/0003-driving-real-lights.md#a-colour-and-a-brightness-at-once) In an
  effect, such a bulb can show other colours than those that it is told.
- **A bulb can say that it is off and be lit all the same.** IKEA's KAJPLATS with firmware 1.2.0
  have done that. Home Assistant cannot see it, and so FauxLed cannot either. It avoids
  [what seems to cause it](adr/0003-driving-real-lights.md#bulbs-that-go-their-own-way), which has
  only been tried on simulated bulbs yet.
- A scene brings back the effect, the brightness and the first colour, or the colour temperature.
  Add the entities for the master speed, palette, seconds per spot, direction, intensity, softness,
  depth and width to it, and it brings these back too. For the last three, you may have to choose
  the scene a second time, if the effect that was on before does not have them. The other two
  colours and playlists cannot be in a scene. A script can set everything.
- Two strips with a light in common both send to it. Switch one off first.
- Lights of the Z-Wave.Me integration ignore a brightness that comes with a colour, so dark parts of
  an effect are too bright on them.

## Troubleshooting

| What you see | What it means |
|---|---|
| "FauxLed has no effect called …" | An action or a scene asks for an effect that is [gone since an update](#effects-of-earlier-versions), or its name has a mistake in it. |
| Since an update, an automation, a template or a card does not notice any more which effect is on | It compares the attribute `effect` with an old name. [Give it the new one.](#old-names-of-effects) |
| "… shows Solid where it had an effect that FauxLed has no more …" in the log | The strip was showing [an effect of an earlier version](#effects-of-earlier-versions). Choose another one. |
| "The FauxLed core is missing" in the log | The source code was installed instead of `fauxled.zip`. [Install the zip.](../README.md#install) |
| A light flickers or lags behind | Turn off **Fade between frames** for it. |
| A light goes on changing after the strip was switched off | It has fallen behind in the [delivery mode](#delivery-mode) Send only. Choose Readback, or a lower frame rate. |
| A light is lit, and Home Assistant says that it is off | The bulb [has made a mistake](#limitations) that nobody can see from outside. Switch it on and off by itself. If that does not help, take its power away for a moment. |
| A light that you switch on goes off again | Its strip was switched off, and FauxLed only knows what is [switched on in Home Assistant](#a-single-bulb). Use that, or take the light out of the strip. |
| "… takes the commands of the strip … and shows something else …" in the log | The light has answered every command in plain light, and has reported another colour or brightness six times. It is left alone until you change something. Try the same in Home Assistant's own dialog for the light. |
| A light changes in steps | It answers slowly, which shows while plain light changes. The sensor "Highest latency" says how slowly. [Native effects](#native-effects) are made for such lights. |
| "Custom element doesn't exist: fauxled-card" | The dashboard was open before FauxLed was there. [Reload it.](#the-fauxled-card) In safe mode, Home Assistant loads no cards of integrations. |
| Frame rate and Delivery mode are unavailable | A [native effect](#native-effects) is on, and has no use for them. |
| Softness, Depth or Width is unavailable | The effect that is on [has no use for it](#softness-depth-and-width). |
| All lights change in steps, or Home Assistant is slow while a strip is on | The server has too much to do. [Keep the lights out of the history](#keep-the-lights-out-of-the-history), and then lower the [frame rate](#frame-rate). |
| One light is brighter than the others | Lower its brightness under **Calibrate a light**. |
| In plain light, one bulb has another colour or another white than the others | Somebody has set it by hand. [Choose the colour of the strip once more](#a-single-bulb), and all bulbs get it again. If that does not help, look at what Home Assistant says of the bulb. If it reports the same as the others, they are told the same, and make different whites of it. |
| "… cannot show all colours …" in the log | It is a white light, and shows what it can. Or the strip has a [temperature](#white-light) that only other lights of it can show. |
| "… does not take commands …" in the log | Home Assistant reports errors for this light. FauxLed keeps trying, at most 30 seconds apart. |
| The colour of the strip changes nothing | Runner Wave, Runner Dark and the auroras take their colours from the palette, and so does Runner Random if you have chosen one. Choose Solid or Candle, or the palette `* Color 1`. |
| In Runner Random, all lights have the same colour | With the palette `Default`, it only draws the colours of the strip, and there is [only one](#colours-by-chance). Choose a palette, or a second colour with `fauxled.set_colors`. |
| The palette changes nothing | Solid and Candle have the colours of the strip. |
| An effect is slower than "Seconds per spot" says | No tick is shorter than [half a second](#seconds-per-spot), and the master speed counts too. The sensor "Fades on time" says how long a tick is. |
| In an effect, a light misses a colour now and then, or everything comes too late | Your lights or their network cannot carry so many commands. Choose [more seconds per spot](#seconds-per-spot). |
| All lights but one or two are off | The effect is [Runner Dark or Runner Random](#native-effects). |
| An effect ends by itself, and the strip turns white | Something sets a [colour temperature](#white-light), such as an automation that follows the daylight. Leave the strip out of it. |

If that does not help, run the self-test, download the diagnostics and
[open an issue](https://github.com/sanderkooger/FauxLed/issues).

## Try a change on your own lights

This is for those who change FauxLed. `tools/bench_lights.py` runs the code of your checkout in your
own Home Assistant, tests it on your strip and measures the framerate for
[Benchmarks.md](../Benchmarks.md). You need a strip and [uv](https://docs.astral.sh/uv/).

```sh
export HASS_URL=http://homeassistant.local:8123
export HASS_TOKEN=…

# The configuration is on another computer, such as one with Home Assistant OS and an SSH add-on:
uv run python tools/bench_lights.py --ssh root@homeassistant.local

# It is on this computer:
uv run python tools/bench_lights.py --config ~/homeassistant
```

`HASS_TOKEN` is a long-lived access token. An administrator makes one on the page that opens with a
click on their name, under **Security**. The script takes it from the environment only, so that it
does not end up in the history of your shell.

What it does, one after the other:

1. **It installs your working tree**, with everything that is not committed yet, in the place of the
   FauxLed that is there. For that it needs the configuration directory, the one that has
   `configuration.yaml` in it.
2. **It restarts Home Assistant**, because that is the only way to load other code. **Nothing in
   your home that needs Home Assistant works until it is back**, which takes a minute or more. So
   the script asks first. If Home Assistant runs the same code already, it skips these two steps.
3. **It runs the [self-test](#self-test)** and says of each effect and each light whether it passed.
   All of them take about fourteen seconds, at two seconds each.
4. **It lets Solid go from colour to colour for a minute** and counts the frames that the lights
   answer.
5. **It puts the lights back** as they were before the restart, and tells you if one of them does
   not look the same. The strip gets its own frame rate and delivery mode back. If a
   [native effect](#native-effects) was on, the strip goes off for a moment for that. All of this
   also happens after an error and after Ctrl+C.
6. **It writes a row into Benchmarks.md**, or replaces the one for the same lights and the same
   delivery mode.

If an effect fails on any light, it says so, writes nothing down and ends with exit code 1. Leave
the lights alone while it runs: switching the strip stops the self-test.

| Option | Meaning |
|---|---|
| `--effects "Runner Wave" "Aurora (native)"` | Test only these effects, such as the one that you are working on |
| `--seconds 30` | Play each of them for longer. With one or two effects, that gives you a steady look at them. |
| `--delivery-mode send_only` | Do all of it in the [delivery mode](#delivery-mode) Send only. The framerate then says how many commands Home Assistant accepts, and [not what the bulbs do](../Benchmarks.md#what-it-is-in-send-only). Without this option it is Readback, whatever the strip is set to. |
| `--strip light.shelf` | Which strip, if you have several |
| `--config DIR` | The configuration directory. With `--ssh`, it is on the other computer, and usually `/config`. |
| `--ssh USER@HOST`, `--key FILE` | How to reach the other computer. Everything else that `ssh` needs, such as a port, can be in `~/.ssh/config`. |
| `--restart "ha core restart"` | A command that restarts Home Assistant, if its own action `homeassistant.restart` does not work for you. It runs where the configuration is. |
| `--bulb-type NAME` | What to call your bulbs, if Home Assistant does not know their model |
| `--yes` | Do not ask before the restart |

To see what waiting for the lights costs, run it once in each mode. Both rows then stand side by
side, and Home Assistant does not have to restart again:

```sh
uv run python tools/bench_lights.py --ssh root@homeassistant.local
uv run python tools/bench_lights.py --ssh root@homeassistant.local --delivery-mode send_only
```

If you have no strip yet, the script installs FauxLed and stops. [Add a
strip](../README.md#add-a-strip), and run it again. Your code stays installed. To go back,
[install a release](../README.md#install).

## Remove FauxLed

Delete the strips in **Settings → Devices & services → FauxLed**. Their lights stay as they are.
Then remove FauxLed in the Marketplace or in HACS, or delete the directory `custom_components/fauxled`,
and restart Home Assistant.
