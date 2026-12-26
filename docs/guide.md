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
  three [native effects](#native-effects), and then the others by name.
- **Colour** is the first colour of the effect. It matters if the effect uses its first colour and
  the palette does not replace it, as in Solid or Breathe with the palette `Default`.
- **Colour temperature** is [plain white light](#white-light).
- **Transition** is how long the change takes. Without one, changes take 0.75 seconds, as in WLED.
- **Switching off** switches all lights of the strip off.

After a restart the strip goes on where it was. While it is on, its lights belong to it: if you
change one of them by hand, it stays that way until the strip has something new to show on it.

| Attribute | Meaning |
|---|---|
| `effect`, `effect_list` | The effect, and those to choose from: Solid, the [native effects](#native-effects), and then the others by name |
| `color_temp_kelvin` | The temperature of [white light](#white-light), and nothing while the strip shows colours |
| `speed` | The speed slider of the effect, 0–255 |
| `master_speed` | How fast time runs for the strip, 0.1–5 |
| `intensity` | The second slider of the effect, 0–255. Its meaning depends on the effect. |
| `palette`, `palette_list` | The palette, and those to choose from |
| `colors` | The three colours of WLED. The first is that of the light. |
| `custom1`, `custom2`, `custom3` | The custom sliders, 0–255, but 0–31 for the third |
| `check1`, `check2`, `check3` | The checkboxes, `true` or `false` |
| `seconds_per_spot`, `direction` | How fast and where a [native effect](#native-effects) runs |
| `controls` | [The controls that the effect has](#the-controls-of-an-effect), and what WLED calls them |
| `playlist`, `playlist_entry` | [The playlist](#playlists) that plays, and the number of the entry that is on |
| `delivery_mode` | Whether the strip waits until its lights have answered: [`readback` or `send_only`](#delivery-mode). While a native effect is on, it is always `readback`. |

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
- **An effect can be in a white too.** Give both in one action, such as `effect: Breathe` and
  `color_temp_kelvin: 4000`. Lights with colour then mix that white as a colour, and it can look
  warmer than their own white.
- **If no light has colour**, a temperature does not end the effect. It is the first colour of the
  effect then, as a colour is on other strips.

## The controls of an effect

An effect uses some of WLED's controls, and leaves the others alone. The attribute `controls` tells
which. For Meteor, it has these among others, so `custom1` is the number of meteors:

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

All others have a service. The page of the strip also has the [frame rate](#frame-rate) and the
[delivery mode](#delivery-mode).

An effect may bring its own settings when it is chosen, as in WLED. So set its controls after it. A
control that WLED shows but that does nothing here is not in the list.
[provenance.md](provenance.md#undetermined) says which and why.

## Native effects

WLED's effects are made of frames: ten times a second, there is a new colour for every light. A
smart bulb often needs half a second to answer, so it misses most of them. **A native effect is made
of fades instead.** FauxLed tells a light a colour and how long to take, and the light does the rest
by itself. So it can move smoothly, and only gets its next command seconds later. There are three,
and they are FauxLed's own, not WLED's:

| Effect | What you see | Its controls |
|---|---|---|
| **Handover** | One light is handed on along the strip. While the next one comes up, the one before goes down. | the first colour for the light, the second for the ground, palette, seconds per spot, direction |
| **Runner** | A wave of colours runs along the strip. When a colour reaches a light, the one before it goes on to the next colour. | palette, seconds per spot, direction |
| **Spread** | The palette lies along the strip, and stands still. | palette |

With the palette `Default`, Runner and Spread show a rainbow, and Handover the first colour. With
any other palette, every pass of Handover has another one of eight colours from it.

They are in the list of effects, right after Solid, and can be used like all others. **So far, they
have only been tried on simulated lights.** How smoothly a bulb fades, and which colours it shows on
the way, is up to its maker.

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

The number **Seconds per spot**, on the page of the strip, is how long a colour takes from one light
to the next. It goes from 0.1 to 60, and starts at 4: along five lights, a wave then takes 20
seconds. Change it whenever you like. Everything stays where it is, and goes on at the new pace.
WLED's speed slider does nothing here, but the master speed counts.

A light needs time to answer before its next command, and a network of bulbs cannot carry any number
of them. So a fade lasts at least one and a half times as long as your lights take to answer, and a
strip sends five commands a second at most, besides those for a change. If your pace is too fast for
that,

- **Runner shows fewer colours.** The wave still runs as fast as you want, but every fade lasts over
  several spots. On more than 20 lights, that is so at four seconds already.
- **Handover gets slower.** It never takes less than 0.4 seconds per spot, and from the centre or
  from the ends not less than 0.8.

### Direction

| Direction | In actions | Where the effect runs |
|---|---|---|
| Forward | `forward` | From the first light to the last. It starts with this one. |
| Backward | `backward` | From the last light to the first |
| From the center outward | `center_out` | From the middle to both ends |
| From the ends inward | `edges_in` | From both ends to the middle |
| Back and forth | `back_and_forth` | To one end and back again |

### Do the lights keep up?

The sensor **Fades on time** says how many of the last hundred fades began when they should, or no
more than a tenth of a second later. It also has these attributes:

| Attribute | Meaning |
|---|---|
| `seconds_per_spot` | How long a colour really takes from one light to the next. That is your number divided by the master speed, or more if that is too fast. |
| `spots_per_fade` | How many spots a fade lasts. With 1, every light shows every colour. |
| `knots_skipped` | How many changes of colour the lights have missed, because they were busy for longer than a fade |

A light that takes longer than usual to answer skips what it has missed, and is back in step with
its next fade. The others do not wait for it. If the sensor stays below 100 %, a higher number of
seconds per spot gives the lights more time.

### What else is different

- **A new colour, palette or direction takes a few seconds.** All lights set out for it at once, and
  are there with the next step of the effect, whatever transition was asked for. Only Spread has no
  steps, and takes the transition. The brightness and switching off do not wait for a step either.
- **The [frame rate](#frame-rate), the [delivery mode](#delivery-mode) and the sensor "Tick rate"
  are unavailable** while a native effect is on. It has no frames, and always waits until a light
  has answered. An action that sets one of them does nothing then. Afterwards, they are as they
  were.
- **The dark lights of Handover glow a little.** One that is told to go dark would switch off, so
  they go down to their lowest brightness. The second colour gives the ground a colour of its own.
- **A light that cannot fade jumps** from one colour to the next. So does one for which you have
  turned off [**Fade between frames**](#options).
- **With the palette `* Random Cycle`**, every wave of Runner and every pass of Handover has new
  colours. Spread keeps those that it began with.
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

Capitals do not matter in the names of effects and palettes. In Sunrise and Slow Transition, the
speed is [a number of minutes](#light-that-changes-for-minutes). In Percent, the intensity is how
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
      effect: Color Clouds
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
    effect: Scanner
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

**Sunrise** begins when you choose it, and again when you switch the strip on with it. The speed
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
      effect: Sunrise
      brightness_pct: 100
  - action: fauxled.set_speed
    target:
      entity_id: light.shelf
    data:
      speed: 30
```

Switch the strip off some time before the next morning. If Sunrise is still running then, it goes on
instead of beginning again. If you change the minutes on the way, the sun fades over to where it
would stand by then.

**Slow Transition** turns whatever the strip shows into another colour or palette, in up to 255
minutes. The speed is how many. The effect comes with 0, which means at once, so set the minutes
right after it, and then the colour or the palette:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: Slow Transition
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
        - effect: Color Clouds
          palette: Sunset
          duration: "01:30:00"
        - effect: Breathe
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
| `effect` | | The name of the effect |
| `duration` | 10 | From a second to a day: seconds, `"hh:mm:ss"`, or hours, minutes and seconds |
| `palette`, `speed`, `intensity`, `color1` to `color3`, `custom1` to `custom3`, `check1` to `check3` | as usual for the effect | As in the services |
| `seconds_per_spot`, `direction` | 4 and `forward` | The pace and the direction of a [native effect](#native-effects) |

- After the last round, the strip stays on the last entry.
- `fauxled.next_effect` and `fauxled.previous_effect` go through the entries.
- **Choosing an effect ends the playlist**, even if it is the one that is on. So does a scene with
  the strip in it, and [plain white light](#white-light). Another colour, palette or speed holds
  until the next entry.
- While the strip is off, the playlist waits. After a restart, it goes on where it was.
- If two entries in a row have the same effect, it goes on, and only its controls change.
- To keep a playlist for later, put the action into a script.

## Self-test

The self-test plays every effect for two seconds, and then goes on with what the strip was doing. It
takes about five minutes, six if the lights answer slowly, and up to seven with a low
[frame rate](#frame-rate). Switching the strip on or off stops it.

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
      - Rainbow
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

Try five first. Calm effects, such as Aurora, Color Clouds, Pacifica and Sunrise, look the same even
at one or two. What flashes or runs, such as Morse Code, Heartbeat and PacMan, changes most, because
the lights miss what happens between two frames. A strip also obeys its controls with the next
frame: at one frame a second, that is up to a second later.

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

**To compare both modes**, have the self-test play Rainbow for a minute in each of them, and divide
`accepted` by the `seconds`. In Send only, that is how many commands for a light Home Assistant
accepts in a second:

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
      - Rainbow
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
  Add the entities for speeds, intensity, palette, seconds per spot and direction to it, and it
  brings these back too. If the effect has a speed or a palette of its own, that one may win until
  you choose the scene again. The other controls and playlists cannot be in a scene. A script can
  set everything.
- Two strips with a light in common both send to it. Switch one off first.
- Lights of the Z-Wave.Me integration ignore a brightness that comes with a colour, so dark parts of
  an effect are too bright on them.

## Troubleshooting

| What you see | What it means |
|---|---|
| "The FauxLed core is missing" in the log | The source code was installed instead of `fauxled.zip`. [Install the zip.](../README.md#install) |
| A light flickers or lags behind | Turn off **Fade between frames** for it. |
| A light goes on changing after the strip was switched off | It has fallen behind in the [delivery mode](#delivery-mode) Send only. Choose Readback, or a lower frame rate. |
| A light moves in steps | It answers slowly. The sensor "Highest latency" shows how slowly. [Native effects](#native-effects) are made for such lights. |
| Frame rate and Delivery mode are unavailable | A [native effect](#native-effects) is on, and has no use for them. |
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
4. **It shows Rainbow for a minute** and counts the frames that the lights answer.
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
| `--effects "Fire 2012" Blink` | Test only these effects, such as the one that you are working on |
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
uv run python tools/bench_lights.py --ssh root@homeassistant.local --effects Rainbow
uv run python tools/bench_lights.py --ssh root@homeassistant.local --effects Rainbow \
  --delivery-mode send_only
```

If you have no strip yet, the script installs FauxLed and stops. [Add a
strip](../README.md#add-a-strip), and run it again. Your code stays installed. To go back,
[install a release](../README.md#install).

## Remove FauxLed

Delete the strips in **Settings → Devices & services → FauxLed**. Their lights stay as they are.
Then remove FauxLed in the Marketplace or in HACS, or delete the directory `custom_components/fauxled`,
and restart Home Assistant.
