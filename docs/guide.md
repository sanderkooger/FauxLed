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
- A light that takes long to answer gets fewer frames. It does not slow down the others.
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
| Fade between frames | on | Turn it off if the light flickers or lags behind. It then jumps from frame to frame, and in a [native effect](#native-effects) from colour to colour. |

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
- **Effect:** the list begins with **Solid**, which is plain light in one colour. Then come the
  thirteen [native effects](#native-effects), and then WLED's, whose names begin with `L-`.
  [Why they do](#the-two-families-of-effects)
- **Colour** is the first colour of the effect. It matters if the effect uses its first colour and
  the palette does not replace it, as in Solid or L-Breathe with the palette `Default`.
- **Colour temperature** is [plain white light](#white-light).
- **Transition** is how long the change takes. Without one, changes take 0.75 seconds, as in WLED.
- **Switching off** switches all lights of the strip off.

After a restart the strip goes on where it was. While it is on, its lights belong to it: if you
change one of them by hand, it stays that way until the strip has something new to show on it.

| Attribute | Meaning |
|---|---|
| `effect`, `effect_list` | The effect, and those to choose from: Solid, the [native effects](#native-effects), and then WLED's, which begin with `L-` |
| `color_temp_kelvin` | The temperature of [white light](#white-light), and nothing while the strip shows colours |
| `speed` | The speed slider of the effect, 0–255 |
| `master_speed` | How fast time runs for the strip, 0.1–5 |
| `intensity` | The second slider of the effect, 0–255. Its meaning depends on the effect. |
| `palette`, `palette_list` | The palette, and those to choose from |
| `colors` | The three colours of WLED. The first is that of the light. |
| `custom1`, `custom2`, `custom3` | The custom sliders, 0–255, but 0–31 for the third |
| `check1`, `check2`, `check3` | The checkboxes, `true` or `false` |
| `seconds_per_spot`, `direction` | How fast and where a [native effect](#native-effects) runs |
| `softness`, `depth`, `width` | [What else some of the native effects have](#softness-depth-and-width) |
| `unsuitable_effects`, `unsuitable_reasons` | [The effects that cannot be chosen](#effects-that-do-not-suit-every-strip) on this strip, and why not |
| `controls` | [The controls that the effect has](#the-controls-of-an-effect), and what WLED calls them |
| `members` | The lights of the strip in their order, each with its `entity_id` and its `name` |
| `playlist`, `playlist_entry` | [The playlist](#playlists) that plays, and the number of the entry that is on |
| `delivery_mode` | Whether the strip waits until its lights have answered: [`readback` or `send_only`](#delivery-mode). While a native effect is on, it is always `readback`. |

### The two families of effects

The name of an effect says what it is made of, and so which lights it suits. This is the order of
the list:

| Effects | Made of | For |
|---|---|---|
| **Solid** | plain light | all lights |
| Thirteen native effects, such as **Runner** | fades, [seconds apart](#native-effects) | lights that answer slowly |
| 134 effects of WLED, such as **L-Rainbow** | frames, ten a second | lights that answer fast |

**The `L-` stands for "legacy".** It means the way in which these effects reach the lights: with a
command for every frame. It does not mean the effects. They are still WLED's, with its names, its
controls and its defaults, and FauxLed computes every frame of them exactly. But a bulb that answers
twice a second misses most of the frames, so it cannot show them exactly.

Where WLED's documentation leaves something open about an effect, FauxLed had to choose.
[provenance.md](provenance.md#undetermined) says where. The palettes have WLED's plain names.

### Old names of effects

In earlier versions, WLED's effects had no `L-`. **The old names still work, and always will**,
wherever you choose an effect: in every action, script, automation and scene, and in the entries of
a playlist. "Rainbow" shows L-Rainbow, and "Aurora" shows L-Aurora. After the update, a strip goes
on with what it was showing. So you do not have to change any of that. Only the list does not have
the old names any more, and the strip never says them.

**Whatever reads the effect needs the new name.** If a template, a condition or a trigger compares
the attribute `effect` with "Aurora", it is silently never true again, because the strip now says
"L-Aurora". There is no error, and the log does not mention it. The same goes for cards that compare
it. Google Assistant takes the names from the list, so it only knows the new ones.

To find these places, search your automations, scripts, templates and dashboards for `effect`. Then
write the new name there, as in this condition:

```yaml
alias: Dim the northern lights at midnight
triggers:
  - trigger: time
    at: "00:00:00"
conditions:
  - condition: state
    entity_id: light.shelf
    attribute: effect
    state: L-Aurora
actions:
  - action: light.turn_on
    target:
      entity_id: light.shelf
    data:
      brightness_pct: 20
```

A template that has both names is right before and after the update:

```jinja
{{ state_attr('light.shelf', 'effect') in ('Aurora', 'L-Aurora') }}
```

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

- **Each light shows the white in its own way.** One with whites of a temperature uses these, and
  one with colour only mixes the white as a colour. One that can only be dimmed gives its full
  light, at the brightness of the strip.
- **The range** goes from the warmest white of any light to the coldest. A light that cannot go as
  far shows the nearest white that it has, and the log says so once.
- **There is no fade between a colour and a temperature**, whatever the transition: a bulb has a
  mode for each, and would show other colours on the way. The brightness still fades, and so does
  one white to another.
- **An effect can be in a white too.** Give both in one action, such as `effect: L-Breathe` and
  `color_temp_kelvin: 4000`. Lights with colour then mix that white as a colour, and it can look
  warmer than their own white.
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
| `speed_entity` | The same for the number of the effect speed |

```yaml
type: custom:fauxled-card
entity: light.shelf
name: Bookcase
icon: strip
```

You will hardly ever need the last four. `select.shelf_palette` and `number.shelf_effect_speed`
belong to `light.shelf`, and the card also finds them if you have renamed them, or if Home Assistant
has put the name of a room in front, as in `number.living_room_shelf_effect_speed`.

This is in the popup, and all of it works with the keyboard too:

| Part | What it does | Keys |
|---|---|---|
| The button at the top | Switches the strip on and off | Space, Enter |
| Four dots | The first one switches the strip as well. The others choose what is above them: the brightness, the colour or the colour temperature. The popup begins with what the strip is showing. | Space, Enter |
| Brightness | One command when you let go, on the tile as well. At the very left, the strip switches off. | Arrows for 1 %, Page Up and Page Down for 10 %, Home, End |
| Colour | The first colour of the strip, on a wheel. It follows your finger, twice a second. | Left and right, or Page Up and Page Down, for another hue. Up and down, or Home and End, for less or more white in it |
| Colour temperature | [White light](#white-light), from the warmest to the coolest that the lights have. It follows your finger too. | Arrows for 50 K, Page Up and Page Down for 500 K, Home, End |
| Eight preset colours | Four whites and four colours, [the same as in Home Assistant](#the-preset-colours). The one that the strip shows has a ring. | Space, Enter |
| Effect | All effects, in the order of the list. Those that [do not suit the strip](#effects-that-do-not-suit-every-strip) are pale and say why. | Up and down, Home, End, the first letters of a name, and then Enter |
| Seconds per spot, or Speed | How fast the effect is. A [native effect](#native-effects) has [seconds per spot](#seconds-per-spot), and a higher number is slower. One of WLED's has a speed from 0 to 255. One command when you let go. It is only there if the effect has one of the two. | Arrows for 0.1 seconds, or for 1 of the speed. Page Up and Page Down for ten times that, Home, End |
| Palette | All palettes. The colours of the one that is on are larger, and also there while the list is closed. The four that are made of the strip's own colours, such as `* Color 1`, show those that it has now. | The same |
| Bulbs | A row for each light of the strip, with its name and a slider for [its own brightness](#a-single-bulb). One command when you let go. At the very left, the bulb switches off. | The same as for the brightness |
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

A slider below **Bulbs** does the same as the bulb's own dialog in Home Assistant: it calls
`light.turn_on` for that bulb, and the strip is told nothing. How long that lasts depends on what
the strip is doing:

| The strip | The bulb |
|---|---|
| is off, or shows Solid or another effect that stands still | stays as you have set it |
| runs an effect that changes the brightness, such as Swell or L-Breathe | goes back to the effect with its next command |
| runs an effect that changes only colours | keeps its brightness, and goes on in the colours of the effect. If you have switched it off, it comes on again. |

The brightness of the strip is for all of its bulbs, so moving that slider makes them equal again.
If a bulb should always be darker than the others, use its [calibration](#options) instead.
[Why it works like this](adr/0023-per-bulb-control.md#who-has-the-last-word)

### The preset colours

These are the colours that Home Assistant's own dialog begins with. If you have chosen others there,
the card does not know of them. A tap on one calls `light.turn_on` with this:

| Preset | Lights with colours and whites | Lights with colours only |
|---|---|---|
| Warmest white | `color_temp_kelvin` 1801 | `rgb_color` [255, 137, 14] |
| Warm white | `color_temp_kelvin` 3379 | `rgb_color` [255, 193, 141] |
| Cool white | `color_temp_kelvin` 4957 | `rgb_color` [255, 228, 206] |
| Coolest white | `color_temp_kelvin` 6535 | `rgb_color` [255, 254, 250] |
| Light blue | `rgb_color` [127, 172, 255] | the same |
| Lavender | `rgb_color` [215, 150, 255] | the same |
| Pink | `rgb_color` [255, 158, 243] | the same |
| Coral | `rgb_color` [255, 110, 84] | the same |

The kelvins are those of a strip that goes from 1801 to 6535 K. On yours, they go in the same even
steps from its warmest to its coolest white. Lights without colours only have the four whites.

## The controls of an effect

An effect uses some of WLED's controls, and leaves the others alone. The attribute `controls` tells
which. For L-Meteor, it has these among others, so `custom1` is the number of meteors:

| Control | WLED calls it |
|---|---|
| `intensity` | Trail |
| `custom1` | # of Meteors |
| `check3` | Smooth |

The controls that mean the same in every effect are also on the page of the strip, in **Settings →
Devices & services → FauxLed**. They can go on a dashboard and into automations like any other
entity:

| Entity | Control |
|---|---|
| Effect speed | `speed` |
| Effect intensity | `intensity` |
| Master speed | `master_speed` |
| Palette | `palette` |
| Seconds per spot | `seconds_per_spot`, for [native effects](#native-effects) only |
| Direction | `direction`, for native effects only |
| Softness, Depth, Width | `softness`, `depth` and `width`, [for some of the native effects](#softness-depth-and-width) |

All others have a service. The page of the strip also has the [frame rate](#frame-rate) and the
[delivery mode](#delivery-mode).

An effect may bring its own settings when it is chosen, as in WLED. So set its controls after it. A
control that WLED shows but that does nothing here is not in the list.
[provenance.md](provenance.md#undetermined) says which and why.

## Native effects

WLED's effects are made of frames: ten times a second, there is a new colour for every light. A
smart bulb often needs half a second to answer, so it misses most of them. **A native effect is made
of fades instead.** FauxLed tells a light a colour and how long to take, and the light does the rest
by itself. So it can move smoothly, and only gets its next command seconds later. There are
thirteen, and they are FauxLed's own, not WLED's:

| Effect | What you see | Its controls |
|---|---|---|
| **Aurora (native)** | Soft swells of light drift along the strip and fade away, like northern lights. | palette, seconds per spot, direction, softness, depth, width |
| **Aurora 2 (native)** | The same, but livelier and in other colours | the same |
| **Curtain** | A front runs along the strip, and every light keeps the colour that it brings. The next front has the next colour. | palette, seconds per spot, direction, softness |
| **Duet** | Every other light has one of two colours, and then they swap. It is for two to eight lights. | the first two colours, palette, seconds per spot, softness |
| **Embers** | Here and there, a light begins to glow and slowly goes out. | palette, seconds per spot, depth |
| **Handover** | One light is handed on along the strip. While the next one comes up, the one before goes down. | the first colour for the light, the second for the ground, palette, seconds per spot, direction |
| **Horizon** | The sun comes up once, slowly, from one end of the strip to the other. Then the strip stays as it is. | palette, seconds per spot, direction |
| **Runner** | A wave of colours runs along the strip. Every light does what the one before it did. | palette, seconds per spot, direction |
| **Spread** | The palette lies along the strip, and stands still. | palette |
| **Swell** | Light runs through the strip, and no colour changes. | the first colour, palette, seconds per spot, direction, softness, depth, width |
| **Tide** | Cooler white runs through warm white. It needs lights whose white can be adjusted. | seconds per spot, direction, softness, depth, width |
| **Trail** | A light runs along the strip and leaves a tail, which shows where it came from. | the first colour for the light, the second for the ground, palette, seconds per spot, direction, width |
| **Weather** | Every light wanders slowly through the palette, and mostly looks much like its neighbours. | palette, seconds per spot |

With the palette `Default`, each has colours that suit it: Runner, Curtain and Spread a rainbow,
Horizon the palette Fire, Weather Cloud, Embers Orangery, and the auroras WLED's palettes Aurora and
Aurora 2. Handover, Trail and Swell have the first colour then, and Duet the first two. With any
other palette, every pass of Handover and Trail has another colour of it, and Duet has the two that
differ the most.

They are in the list of effects, right after Solid, and can be used like all others. The two auroras
have " (native)" behind their names because "Aurora" by itself is an
[old name](#old-names-of-effects): it leads to L-Aurora, which is WLED's. **So far, all native
effects have only been tried on simulated lights.** How smoothly a bulb fades, and which colours it
shows on the way, is up to its maker.

A calm wave from the middle to both ends, for a script or an automation:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: Runner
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

### Seconds per spot

The number **Seconds per spot** is how long a colour takes from one light to the next. It is on the
page of the strip, and in the popup of [the card](#the-fauxled-card). It goes from 0.1 to 60, and
starts at 4: along five lights, a wave then takes 20 seconds. Change it whenever you like.
Everything stays where it is, and goes on at the new pace. WLED's speed slider does nothing here,
but the master speed counts.

A light needs time to answer before its next command, and a network of bulbs cannot carry any number
of them. So a fade lasts at least one and a half times as long as your lights take to answer, and a
strip sends five commands a second at most, besides those for a change. If your pace is too fast for
that,

- **Runner shows fewer colours** of its palette. Those that one would miss the least go first, and
  the wave still runs as fast as you want. If a fade has to last a second, five lights show all of
  Rainbow from 3.2 seconds per spot on, and only red, green and blue at one.
- **Weather and the auroras get slower.** At four seconds per spot, Weather already does on more
  than 40 lights, and the auroras do on more than 20.
- **Handover, Trail and Curtain get slower too.** The first two never take less than 0.4 seconds
  per spot, and Curtain 0.2. From the centre or from the ends, it is twice as much.
- **The others make longer waves**, or more time between two swaps or embers.

**Horizon** takes 45 seconds for each light at one second per spot, and three minutes at four. More
than that it never takes. The next light begins one spot later. Choose the effect again for another
sunrise.

### Direction

| Direction | In actions | Where the effect runs |
|---|---|---|
| Forward | `forward` | From the first light to the last. It starts with this one. |
| Backward | `backward` | From the last light to the first |
| From the center outward | `center_out` | From the middle to both ends |
| From the ends inward | `edges_in` | From both ends to the middle |
| Back and forth | `back_and_forth` | To one end and back again |

Horizon and the auroras do not go back and forth, and run forward then. Spread, Weather, Embers and
Duet have no direction at all.

### Softness, depth and width

| Number | From … to | At first | What it does |
|---|---|---|---|
| Softness | 0 to 100 % | 100 % | For how much of the time between two crests, fronts or swaps a light changes. With less of it, a light keeps what it shows for longer, and then changes more quickly. |
| Depth | 0 to 100 % | 80 % | How much of the light is missing between two crests. In Tide, it is how far the white goes from the coolest that your lights have to the warmest. |
| Width | 0 to 100 spots | 0 | How many lights a swell or the tail of Trail covers. With 0, the effect decides: a swell is as wide as the strip, a tail half as long, and the narrowest swell of an aurora five spots wide. |

- **Each of them is unavailable while an effect is on that has no use for it.** So choose the effect
  first in an automation. An action that comes earlier changes nothing, and there is no error. An
  entry of a [playlist](#playlists) can have all of them.
- **No light is asked for more than it can do.** However little softness you choose, a fade takes as
  long as your lights need to answer, and an aurora does not go below 50 %.

### Effects that do not suit every strip

**Tide** is white light, so every light of the strip needs a white that can be adjusted, such as the
first and the third kind in [the table at the top](#the-light-of-the-strip). FauxLed does not
imitate it with colours. **Duet** is for two to eight lights, because all of them change at the same
moment.

On other strips, choosing one of them is an error, which says why. For Tide, it names the lights
that cannot do it. The strip goes on as it was. `fauxled.next_effect`, `fauxled.previous_effect` and
the self-test leave such effects out. The attribute `unsuitable_effects` has their names, and
`unsuitable_reasons` says why for each of them. If you change the lights of a strip while one of
them is on, the strip goes on with Solid.

### Do the lights keep up?

The sensor **Fades on time** says how many of the last hundred fades began when they should, or no
more than a tenth of a second later. It also has these attributes:

| Attribute | Meaning |
|---|---|
| `seconds_per_spot` | How long a colour really takes from one light to the next. That is your number divided by the master speed, or more if that is too fast. |
| `spots_per_fade` | How many spots a fade needs. More than one means that the lights or the network need the time, or that the effect is a slow one, such as Weather and Horizon. |
| `palette_knots` | How many colours of the palette the effect uses. In Runner and Horizon, there can be more of them at a slower pace. Empty if the effect does not pick any. |
| `commands_per_second` | How many commands the effect needs for all lights together, on average. It can be a little less if a light happens to need the same colour twice. |
| `commands_per_second_measured` | How many there really were in the last minute, or since something was changed |
| `knots_skipped` | How many changes of colour the lights have missed, because they were busy for longer than a fade |

A light that takes longer than usual to answer skips what it has missed, and is back in step with
its next fade. The others do not wait for it. If the sensor stays below 100 %, a higher number of
seconds per spot gives the lights more time.

### What else is different

- **A new colour, palette or direction takes a few seconds.** All lights set out for it at once, and
  are there with the next step of the effect, whatever transition was asked for. If that is more
  than five seconds away, or if nothing moves as in Spread, they take the transition. The brightness
  and switching off do not wait for a step either.
- **The [frame rate](#frame-rate), the [delivery mode](#delivery-mode) and the sensor "Tick rate"
  are unavailable** while a native effect is on. It has no frames, and always waits until a light
  has answered. An action that sets one of them does nothing then. Afterwards, they are as they
  were.
- **Dark lights glow a little.** One that is told to go dark would switch off, so it goes down to
  its lowest brightness instead. So does a light where the palette is black. In Handover and Trail,
  the second colour gives the ground a colour of its own.
- **A light that cannot fade jumps** from one colour to the next. So does one for which you have
  turned off [**Fade between frames**](#options).
- **With the palette `* Random Cycle`**, there are new colours for every wave of Runner, every pass
  of Handover, every swap of Duet and every ember, and for Trail and Curtain after four of them. All
  others keep those that they began with.
- **The speed, the intensity and the other controls of WLED do nothing.** What an effect uses is in
  the attribute [`controls`](#the-controls-of-an-effect).

## Services

Home Assistant's user interface calls services actions. FauxLed's own all need a strip as their
target. They change what it shows, but never switch it on or off.

| Service | Fields | What it does |
|---|---|---|
| `fauxled.set_effect` | `effect` | Shows another effect |
| `fauxled.next_effect` | | Shows the effect that follows in the list, or the next entry of a playlist |
| `fauxled.previous_effect` | | Shows the effect before in the list, or the entry before in a playlist |
| `fauxled.set_speed` | `speed` 0–255, `master_speed` 0.1–5, or both | Changes the speed without a jump or a restart |
| `fauxled.set_intensity` | `intensity` 0–255 | Changes the second slider |
| `fauxled.set_palette` | `palette`: a name, or WLED's number | Changes the palette |
| `fauxled.set_colors` | `color1`, `color2` and `color3`, or some of them | Changes the colours. Most effects have the second in the background, and few have a third. |
| `fauxled.set_custom_sliders` | `custom1` and `custom2` 0–255, `custom3` 0–31, or some of them | Changes the extra sliders that some effects have |
| `fauxled.set_checkboxes` | `check1`, `check2` and `check3`, or some of them | Turns options of the effect on or off |
| `fauxled.start_playlist` | `entries`, `repeat`, `transition` | Shows effects one after another, [see below](#playlists) |
| `fauxled.stop_playlist` | | Stays on the entry that is on |
| `fauxled.self_test` | `effects`, `duration` | Tests the strip, [see below](#self-test) |

Capitals do not matter in the names of effects and palettes, and
[old names](#old-names-of-effects) of effects work too. In L-Sunrise and L-Slow Transition, the
speed is [a number of minutes](#light-that-changes-for-minutes). In L-Percent, the intensity is how
much of the strip is lit: nothing at 0, and all of it at 100. Above that, it goes dark again from
its start.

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
      effect: L-Color Clouds
      brightness_pct: 40
      transition: 10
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

Two red scanners that cross each other over a dark blue background:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: L-Scanner
    rgb_color: [255, 0, 0]
- action: fauxled.set_colors
  target:
    entity_id: light.shelf
  data:
    color2: [0, 0, 40]
- action: fauxled.set_checkboxes
  target:
    entity_id: light.shelf
  data:
    check1: true # "Dual"
```

### Light that changes for minutes

**L-Sunrise** begins when you choose it, and again when you switch the strip on with it. The speed
says what the sun does:

| Speed | What the sun does |
|---|---|
| 0 | It stands still, in full daylight. |
| 1–60 | It rises in so many minutes, and stays up. 60 comes with the effect. |
| 61–120 | It sets in 1 to 60 minutes, and stays away. |
| 121–255 | It goes up and down all the time, every 26 to 6 seconds. |

A wake-up light that takes half an hour:

```yaml
alias: Wake up with the sun
triggers:
  - trigger: time
    at: "06:30:00"
actions:
  - action: light.turn_on
    target:
      entity_id: light.shelf
    data:
      effect: L-Sunrise
      brightness_pct: 100
  - action: fauxled.set_speed
    target:
      entity_id: light.shelf
    data:
      speed: 30
```

Switch the strip off some time before the next morning. If L-Sunrise is still running then, it goes
on instead of beginning again. If you change the minutes on the way, the sun fades over to where it
would stand by then.

**L-Slow Transition** turns whatever the strip shows into another colour or palette, in up to 255
minutes. The speed is how many. The effect comes with 0, which means at once, so set the minutes
right after it, and then the colour or the palette:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: L-Slow Transition
- action: fauxled.set_speed
  target:
    entity_id: light.shelf
  data:
    speed: 45
- action: fauxled.set_palette
  target:
    entity_id: light.shelf
  data:
    palette: Sunset
```

Every other colour or palette that you set later takes as long.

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
        - effect: L-Color Clouds
          palette: Sunset
          duration: "01:30:00"
        - effect: L-Breathe
          palette: Ocean
          speed: 60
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
| `effect` | | The name of the effect; an [old one](#old-names-of-effects) will do |
| `duration` | 10 | From a second to a day: seconds, `"hh:mm:ss"`, or hours, minutes and seconds |
| `palette`, `speed`, `intensity`, `color1` to `color3`, `custom1` to `custom3`, `check1` to `check3` | as usual for the effect | As in the services |
| `seconds_per_spot`, `direction` | 4 and `forward` | The pace and the direction of a [native effect](#native-effects) |
| `softness`, `depth`, `width` | 100, 80 and 0 | [The other controls](#softness-depth-and-width) of some native effects |

- After the last round, the strip stays on the last entry.
- `fauxled.next_effect` and `fauxled.previous_effect` go through the entries.
- **Choosing an effect ends the playlist**, even if it is the one that is on. So does a scene with
  the strip in it, and [plain white light](#white-light). Another colour, palette or speed holds
  until the next entry.
- While the strip is off, the playlist waits. After a restart, it goes on where it was.
- If two entries in a row have the same effect, it goes on, and only its controls change.
- To keep a playlist for later, put the action into a script.

## Self-test

The self-test plays every effect that [suits the strip](#effects-that-do-not-suit-every-strip) for
two seconds, and then goes on with what the strip was doing. It takes about five minutes, six if the
lights answer slowly, and up to seven with a low [frame rate](#frame-rate). Switching the strip on
or off stops it.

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

**How fast are your lights?** Play one effect for a minute. What a light `answered`, divided by the
`seconds`, is its [framerate](../Benchmarks.md#what-the-framerate-is):

```yaml
- action: fauxled.self_test
  target:
    entity_id: light.shelf
  data:
    effects:
      - L-Rainbow
    duration: 60
```

## Sensors and diagnostics

Each strip has six diagnostic sensors, which are updated every 30 seconds:

| Sensor | Meaning |
|---|---|
| Frames sent | Commands to all lights together |
| Frames skipped | Not sent because nothing had changed |
| Frames dropped | Not sent because the light was still busy. Normal for a slow light. |
| Tick rate | Frames a second that there really were. While the strip is on, it should be the [frame rate](#frame-rate). A native effect has none. |
| Fades on time | How well the lights keep up with a [native effect](#do-the-lights-keep-up). It is unavailable while none is on. |
| Highest latency | The longest that a light took to answer lately. Its attribute `lights` has the usual latency of each light. In Send only, it is [something else](#what-the-numbers-mean), and the attribute `delivery_mode` says so. |

**Download diagnostics**, in the menu of the strip, gives a file for bug reports. It leaves out the
names of the strip and its lights.

## Frame rate

A strip shows ten frames a second, and its lights fade from one to the next. The slider **Frame
rate** on the page of the strip sets how many frames a second it draws, from one up to sixty. A
frame is one command to every light, so at sixty frames a second each light is sent sixty commands
a second. The slider works at once and without a jump, and stays as it is after a restart. It is
unavailable while a [native effect](#native-effects) is on, because that has no frames.

Ten is the usual setting, and the one the figures below are for. The part above ten is for tests:
the bench sets the slider to its highest for its run. Few lights answer that fast. In Readback a
light that answers slowly simply gets fewer frames, so asking for more costs nothing at the
lights; the work of drawing grows with the frame rate, about six times as much at sixty as at ten,
which has not been measured.

Fewer frames mean less work. This is how much of one processor core eight lights took on
[our computer](adr/0008-frame-rate-and-load.md#how-it-was-measured), with all of Home Assistant:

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

Try five first. Calm effects, such as L-Aurora, L-Color Clouds, L-Pacifica and L-Sunrise, look the
same even at one or two. What flashes or runs, such as L-Morse Code, L-Heartbeat and L-PacMan,
changes most, because the lights miss what happens between two frames. A strip also obeys its
controls with the next frame: at one frame a second, that is up to a second later.

## Delivery mode

A light gets one command at a time. The list **Delivery mode** on the page of the strip says when it
gets the next one:

| Mode | When a light gets its next command | Good for |
|---|---|---|
| **Readback**, the usual one | once it has answered the last one | Every day. A slow light gets fewer frames, and so it keeps up. |
| **Send only** | once Home Assistant has accepted the last one | Experiments, such as finding out what the waiting costs, and lights that show a command long before they report it |

In both, a frame that comes in between is dropped, and never kept for later. In Readback, a light
has answered when Home Assistant's call returns. If that is at once, Home Assistant has only handed
the command over. Then the light has answered when it reports a state, and gets a second for that.

- **In Send only, nobody notices if a light falls behind.** It gets up to a command per frame,
  whether it can carry them out or not. It may then do so much later, or lose some, and all numbers
  still look perfect. To find out, switch the strip off: a light that goes on changing has fallen
  behind. A lower [frame rate](#frame-rate) helps, and so does Readback.
- **Often, both are the same.** Matter, Hue, ZHA, Z-Wave JS and WiZ wait for an answer before Home
  Assistant's call returns, whatever FauxLed does. A light that is slow there is as slow in Send
  only. ESPHome and MQTT, and so Zigbee2MQTT, only hand a command over. There, Send only is faster
  if a light takes long to report.
- **You can change it at any time**, also while an effect plays, and it stays that way after a
  restart. The lights fade to where the effect is by then. Back in Readback, that begins up to a
  second later, so that late reports do not count as answers to new commands. During a self-test, it
  cannot be changed.
- **[Native effects](#native-effects) always use Readback**, whatever is chosen here. While one is
  on, the list is unavailable.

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

**To compare both modes**, have the self-test play L-Rainbow for a minute in each of them, and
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
      - L-Rainbow
    duration: 60
- action: select.select_option
  target:
    entity_id: select.shelf_delivery_mode
  data:
    option: readback
```

## Keep the lights out of the history

While an effect runs, Home Assistant stores every change of every light, and every command to it as
well. In [our measurement](adr/0008-frame-rate-and-load.md#what-it-costs), eight lights filled the
database with 2.3 GB a day and nearly doubled the load on the processor. Home Assistant keeps ten
days of that. A [native effect](#native-effects) causes far less, because it sends fewer commands.
So exclude both in `configuration.yaml`, and restart Home Assistant:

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
of Home Assistant. If you want to keep that, leave them out. The database then still grows by 1 GB a
day.

## Flashing

This section is about WLED's effects, and has their names as WLED does. In the list, each of them
has an `L-` before its name.

**Blink, Blink Rainbow, Bpm, Chase Flash, Chase Flash Rnd, Heartbeat, Lightning, Morse Code,
Sparkle Dark, Sparkle+, Strobe, Strobe Mega and Strobe Rainbow flash**, on the whole strip or a part
of it. In PacMan, power dots and frightened ghosts blink, and TV Simulator changes the whole strip
at once, like a television. Candle flickers like a flame, and in Candle Multi each light does so by
itself. In other effects, such as Dissolve, Fairy, Fireworks, Glitter, Halloween Eyes, Phased,
Popcorn, PS Sparkler, PS Starburst, Rain, Sparkle, Twinkle and Wavesins, single lights come and go.
Where something runs along the strip, as in Bouncing Balls, Chase 2, Meteor, PS Chase, PS Pinball,
Running, Sine and Theater, each light goes on and off when it passes.

More than three flashes a second **may trigger seizures in people with photosensitive epilepsy**. On
up to ten lights, no effect goes that far at its default speed, with its default palette or a plain
colour. These things can change that:

- **More speed.** Bpm passes the limit from a speed of about 80, and Tetrix from about 95. Candle
  and Candle Multi come with a speed of 96 and pass it from about 105. Depending on the intensity,
  Chase 2, Chase Flash, Chase Flash Rnd, Fire Flicker and Rain do from about 130, Bouncing Balls,
  Phased and Phased Noise from about 140, others, such as Heartbeat, Oscillate, PS Fire 1D, Running,
  Theater and Twinklecat, from about 150, and PS Chase, PS Dancing Shadows and PS DripDrop from
  about 170 or 180. PacMan comes with a speed of 192, and on a few lights any more is too much. With
  the master speed turned up as well, most effects pass the limit.
- **A palette with many light and dark bands**, such as Rainbow Bands, April Night, Autumn or
  Tiamat. With one of these, Chase Rainbow, Colorloop, Colorwaves, Fill Noise, Fire 2012, Flow, Flow
  Stripe, Glitter, Lake, Noise 1 to Noise 4, Noise Pal, PacMan, Plasma, PS Fire 1D, Railway,
  Rainbow, Rainbow Runner, Sinelon Rainbow and Washing Machine can pass the limit at their default
  speed. In Noise 2, a quarter of all palettes does it, and in Washing Machine one in six, with up
  to nine flashes a second.
- **More than ten lights.** The longer the strip, the more sparks, balls and spotlights there are in
  Fireworks 1D, Rolling Balls, Dancing Shadows, PS Dancing Shadows and PS Fireworks 1D. Sometimes
  too many of them pass a light within a second, even at the default speed. If they are white, that
  happens on 20 lights about 25 times a minute in Fireworks 1D, ten times in Rolling Balls, five
  times in PS Dancing Shadows, and less than once in Dancing Shadows and PS Pinball. From 30 lights
  on, PS Dancing Shadows does it more than once a second. On 50 lights, PS Fireworks 1D does it
  about 40 times a minute, and PS Fire 1D and PS 1D Balance now and then. In other colours it is
  rarer.
- **Chance**, at the highest intensity. In Rain, drops follow each other so closely every few
  minutes. In Glitter, sparkles do about once an hour, on 20 lights or more. So do the drops of PS
  Spray 1D on eight lights, and the balls of PS Pinball, there even at the default intensity.
- **Two settings with white or yellow** make the whole strip pulse slightly, three to four times a
  second: Saw with an intensity of about 64, and Two Dots on exactly six lights with an intensity
  above 240.
- **Two light colours and a dark one in Oscillate.** Its lights then flash up to four times a
  second.

A [frame rate](#frame-rate) of five or less helps against all of them. A light can go up or down
only once in a frame, so none flashes more than three times a second then, whatever the effect and
its speed. A playlist cannot flash by itself, since each of its entries lasts at least a second.

The [native effects](#native-effects) do not come near the limit. Whatever their settings are, no
light flashes more than twice a second.

FauxLed warns, but does not stop you. In the self-test, no effect passes the limit.

## Limitations

- 135 of WLED's 165 strip effects are built. [The list of all effects](parity.md) has the others.
- The [native effects](#native-effects) have not been tried on real bulbs yet.
- A scene brings back the effect, the brightness and the first colour, or the colour temperature.
  Add the entities for speeds, intensity, palette, seconds per spot, direction, softness, depth and
  width to it, and it brings these back too. If the effect has a speed or a palette of its own, that
  one may win until you choose the scene again. Softness, depth and width may need that second time
  too, if the effect that was on before does not have them. The other controls and playlists cannot
  be in a scene. A script can set everything.
- Two strips with a light in common both send to it. Switch one off first.
- Lights of the Z-Wave.Me integration ignore a brightness that comes with a colour, so dark parts of
  an effect are too bright on them.

## Troubleshooting

| What you see | What it means |
|---|---|
| Since an update, an automation, a template or a card does not notice any more which effect is on | It compares the attribute `effect` with an old name. [Give it the new one.](#old-names-of-effects) |
| "The FauxLed core is missing" in the log | The source code was installed instead of `fauxled.zip`. [Install the zip.](../README.md#install) |
| A light flickers or lags behind | Turn off **Fade between frames** for it. |
| A light goes on changing after the strip was switched off | It has fallen behind in the [delivery mode](#delivery-mode) Send only. Choose Readback, or a lower frame rate. |
| A light moves in steps | It answers slowly. The sensor "Highest latency" shows how slowly. [Native effects](#native-effects) are made for such lights. |
| "Custom element doesn't exist: fauxled-card" | The dashboard was open before FauxLed was there. [Reload it.](#the-fauxled-card) In safe mode, Home Assistant loads no cards of integrations. |
| Frame rate and Delivery mode are unavailable | A [native effect](#native-effects) is on, and has no use for them. |
| Softness, Depth or Width is unavailable | The effect that is on [has no use for it](#softness-depth-and-width). |
| "… needs an adjustable white …", "… is for at most … lights …" | [The effect does not suit the strip.](#effects-that-do-not-suit-every-strip) |
| "… goes on with Solid …" in the log | The effect that was on [does not suit the strip](#effects-that-do-not-suit-every-strip) any more, because its lights were changed. |
| All lights move in steps, or Home Assistant is slow while a strip is on | The server has too much to do. [Keep the lights out of the history](#keep-the-lights-out-of-the-history), and then lower the [frame rate](#frame-rate). |
| One light is brighter than the others | Lower its brightness under **Calibrate a light**. |
| "… cannot show all colours …" in the log | It is a white light, and shows what it can. Or you chose a [temperature](#white-light) that only other lights of the strip can show. |
| "… does not take commands …" in the log | Home Assistant reports errors for this light. FauxLed keeps trying, at most 30 seconds apart. |
| The colour of the strip changes nothing | The palette decides the colours. Choose the palette `* Color 1`. |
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
   All of them take about six minutes, at two seconds each. Some [flash](#flashing).
4. **It shows L-Rainbow for a minute** and counts the frames that the lights answer.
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
| `--effects "L-Fire 2012" L-Blink` | Test only these effects, such as the one that you are working on |
| `--seconds 30` | Play each of them for longer. With one or two effects, that gives you a steady look at them. |
| `--delivery-mode send_only` | Do all of it in the [delivery mode](#delivery-mode) Send only. The framerate then says how many commands Home Assistant accepts, and [not what the bulbs do](../Benchmarks.md#what-it-is-in-send-only). Without this option it is Readback, whatever the strip is set to. |
| `--strip light.shelf` | Which strip, if you have several |
| `--config DIR` | The configuration directory. With `--ssh`, it is on the other computer, and usually `/config`. |
| `--ssh USER@HOST`, `--key FILE` | How to reach the other computer. Everything else that `ssh` needs, such as a port, can be in `~/.ssh/config`. |
| `--restart "ha core restart"` | A command that restarts Home Assistant, if its own action `homeassistant.restart` does not work for you. It runs where the configuration is. |
| `--bulb-type NAME` | What to call your bulbs, if Home Assistant does not know their model |
| `--yes` | Do not ask before the restart |

To see what waiting for the lights costs, run it once in each mode, with a single effect to save
time. Both rows then stand side by side, and Home Assistant does not have to restart again:

```sh
uv run python tools/bench_lights.py --ssh root@homeassistant.local --effects L-Rainbow
uv run python tools/bench_lights.py --ssh root@homeassistant.local --effects L-Rainbow \
  --delivery-mode send_only
```

If you have no strip yet, the script installs FauxLed and stops. [Add a
strip](../README.md#add-a-strip), and run it again. Your code stays installed. To go back,
[install a release](../README.md#install).

## Remove FauxLed

Delete the strips in **Settings → Devices & services → FauxLed**. Their lights stay as they are.
Then remove FauxLed in the Marketplace or in HACS, or delete the directory `custom_components/fauxled`,
and restart Home Assistant.
