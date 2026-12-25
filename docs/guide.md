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
- A strip can have any number of lights. Sending gets more expensive with each of them; see
  [the measurements](adr/0003-driving-real-lights.md#what-it-costs).

FauxLed has not been tried on real bulbs yet, only on simulated ones.

## Options

Choose **Configure** at the strip, in **Settings → Devices & services → FauxLed**:

- **Lights and their order.** Effects run from the first light to the last.
- **Calibrate a light**, which corrects one light at a time:

| Option | Default | Meaning |
|---|---|---|
| Brightness | 100 % | How bright this light gets compared with the rest of the strip |
| Fade between frames | on | Turn it off if the light flickers or lags behind. It then jumps from frame to frame. |

## The light of the strip

A strip is a light like any other, with effects:

- **Brightness** is the level of the whole strip. Effects never change it.
- **Colour** is the first colour of the effect. It matters if the effect uses its first colour and
  the palette does not replace it, as in Solid or Breathe with the palette `Default`. The strip
  offers colour only if one of its lights can show it.
- **Transition** is how long the change takes. Without one, changes take 0.75 seconds, as in WLED.
- **Switching off** switches all lights of the strip off.

After a restart the strip goes on where it was. While it is on, its lights belong to it: if you
change one of them by hand, it stays that way until the strip has something new to show on it.

| Attribute | Meaning |
|---|---|
| `effect`, `effect_list` | The effect, and those to choose from |
| `speed` | The speed slider of the effect, 0–255 |
| `master_speed` | How fast time runs for the strip, 0.1–5 |
| `intensity` | The second slider of the effect, 0–255. Its meaning depends on the effect. |
| `palette`, `palette_list` | The palette, and those to choose from |
| `colors` | The three colours of WLED. Only the first can be changed yet. |

## Services

Home Assistant's user interface calls services actions. FauxLed's own all need a strip as their
target. They change what it shows, but never switch it on or off.

| Service | Fields | What it does |
|---|---|---|
| `fauxled.set_effect` | `effect` | Shows another effect |
| `fauxled.next_effect` | | Shows the effect that follows in the list |
| `fauxled.set_speed` | `speed` 0–255, `master_speed` 0.1–5, or both | Changes the speed without a jump or a restart |
| `fauxled.set_intensity` | `intensity` 0–255 | Changes the second slider |
| `fauxled.set_palette` | `palette`: a name, or WLED's number | Changes the palette |
| `fauxled.self_test` | | Tests the strip, [see below](#self-test) |

Capitals do not matter in the names of effects and palettes. An effect may bring its own settings
when it is chosen, so set speed, intensity and palette after it. In Sunrise and Slow Transition, the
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

## Self-test

The self-test plays every effect for two seconds, four and a half minutes in all, and then goes on
with what the strip was doing. Switching the strip on or off stops it.

```yaml
- action: fauxled.self_test
  target:
    entity_id: light.shelf
```

A light passes if it could be reached, answered during every effect and refused nothing. For each
light, the response tells how many commands were sent, answered and failed, how many frames were
dropped, the usual and the highest latency, and whether it can show all colours. The last report is
also in the diagnostics.

## Sensors and diagnostics

Each strip has five diagnostic sensors, which are updated every 30 seconds:

| Sensor | Meaning |
|---|---|
| Frames sent | Commands to all lights together |
| Frames skipped | Not sent because nothing had changed |
| Frames dropped | Not sent because the light was still busy. Normal for a slow light. |
| Tick rate | Frames a second; 10 while the strip is on, 0 while it is off |
| Highest latency | The longest that a light took to answer lately. Its attribute `lights` has the usual latency of each light. |

**Download diagnostics**, in the menu of the strip, gives a file for bug reports. It leaves out the
names of the strip and its lights.

## Keep the lights out of the history

While an effect runs, Home Assistant records every change of every light. In
[our measurement](adr/0003-driving-real-lights.md#what-it-costs), eight lights filled the database
with about 6 GB a day and nearly doubled the load on the processor. So exclude the lights of a strip
in `configuration.yaml`:

```yaml
recorder:
  exclude:
    entities:
      - light.shelf_left
      - light.shelf_middle
      - light.shelf_right
```

If you already have a `recorder:` section, add to that one. The strip's own light can stay: it
changes only when you change it.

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

FauxLed warns, but does not stop you. In the self-test, no effect passes the limit.

## Limitations

- 135 of WLED's 165 strip effects are built. [The list of all effects](parity.md) has the others.
- WLED's second and third colour, and the extra sliders and checkboxes of some effects, keep their
  defaults. No service changes them yet.
- A scene brings back the effect, the brightness and the first colour. Speeds, intensity and palette
  need a call of their own.
- Two strips with a light in common both send to it. Switch one off first.
- Lights of the Z-Wave.Me integration ignore a brightness that comes with a colour, so dark parts of
  an effect are too bright on them.

## Troubleshooting

| What you see | What it means |
|---|---|
| "The FauxLed core is missing" in the log | The source code was installed instead of `fauxled.zip`. [Install the zip.](../README.md#install) |
| A light flickers or lags behind | Turn off **Fade between frames** for it. |
| A light moves in steps | It answers slowly. The sensor "Highest latency" shows how slowly. |
| One light is brighter than the others | Lower its brightness under **Calibrate a light**. |
| "… cannot show all colours …" in the log | It is a white light, and shows what it can. |
| "… does not take commands …" in the log | Home Assistant reports errors for this light. FauxLed keeps trying, at most 30 seconds apart. |
| The colour of the strip changes nothing | The palette decides the colours. Choose the palette `* Color 1`. |

If that does not help, run the self-test, download the diagnostics and
[open an issue](https://github.com/sanderkooger/FauxLed/issues).

## Remove FauxLed

Delete the strips in **Settings → Devices & services → FauxLed**. Their lights stay as they are.
Then remove FauxLed in HACS, or delete the directory `custom_components/fauxled`, and restart Home
Assistant.
