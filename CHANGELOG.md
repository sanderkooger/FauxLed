# Changelog

What changes for the people who use FauxLed. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow
[Semantic Versioning](https://semver.org/): as long as they begin with 0, a new minor version may
break something that worked before, and this file says so.

<!-- Write below "Unreleased" what users will notice. The release gives it a version and a date:
     CONTRIBUTING.md#the-changelog -->

## Unreleased

## 0.12.2 — 31 December 2026

### Changed

- **When the strip comes on, you can see for a moment what a bulb showed last.** Each bulb comes on
  first, and gets its colour and its brightness as soon as it has said so. Before, bulbs were sent
  their colour while they were still off, and some of them lose it then. The slider of a single bulb
  in the card does the same. [Every day](docs/guide.md#every-day)
- **In plain light, a bulb that can fade is told once what has changed, and then left alone.** It
  fades by itself, where it got up to ten commands a second before. If its colour and its brightness
  change together, it fades to the colour first and then to the brightness. Only changes of more
  than ten seconds and lights that cannot fade still need the frame rate.
  [Frame rate](docs/guide.md#frame-rate)
- **Runner Dark and Runner Random need three commands to light a bulb.** On bulbs that take half a
  second to answer, the spot shows late if there is less than a second per spot.

### Fixed

- **Bulbs do not stay lit in an old colour any more when the strip goes off or shows something
  else.** Some bulbs, such as IKEA's KAJPLATS over Matter, lose a colour that they get while they
  are off, or stay lit if they are switched off in the middle of a fade, and say that all is well.
  Now no bulb gets a colour or a brightness before it says that it is on. Its fade ends before it is
  switched off, and nothing follows after that. We have tried that on simulated bulbs only.
  [Limitations](docs/guide.md#limitations)
- **A bulb that shows something else than plain light has told it is told again**, up to five times.
  After that, there is a warning in the log. What you set by hand in Home Assistant stays as it is.
- **A bulb that comes on by itself while its strip is off is switched off again.** What you switch
  on in Home Assistant stays on. A switch on the wall or a remote that works without Home Assistant
  does not count as that. [A single bulb](docs/guide.md#a-single-bulb)
- **A bulb gets one set of commands for a change**, and not seven or eight in two seconds.
- **In an effect, a slow bulb does not go back to an older brightness.** That could happen if it
  took longer than a tick to answer.
- **The sensor "Frames skipped" stands still while plain light does.** It had gone up by up to ten a
  second for every bulb.

## 0.12.1 — 31 December 2026

### Fixed

- **A light that missed that its strip was switched off is told again.** A light that was away at
  that moment, or that refused the command, stayed on. Now it is told as soon as it answers, or
  after pauses that grow to half a minute, as it is while the strip is on. Switching the strip on
  ends that.

## 0.12.0 — 30 December 2026

### Changed

- **A tap on the lightbulb of a bulb switches that bulb on or off**, as on Home Assistant's own
  tile. In 0.11.0, it opened Home Assistant's own dialog for the bulb. You still get that with a tap
  on the name, or if you hold the lightbulb or the name for half a second. Both work also while an
  effect is playing; the effect then takes the bulb back with its next command.
  [A single bulb](docs/guide.md#a-single-bulb)
- **If your finger or your mouse slips away from an icon of the card, nothing happens.** Up to
  0.11.0, the strip was still switched if you lifted it on the icon.

## 0.11.0 — 30 December 2026

### Added

- **Every bulb in the popup of the card has a lightbulb in front of its name.** It shows whether the
  bulb is on, in the bulb's own colour. A tap on it or on the name opens Home Assistant's own dialog
  for this bulb, as long as no effect is playing. If you hold one of them for half a second, the
  dialog opens at any time. The slider only sets the brightness, and never opens anything.
  [A single bulb](docs/guide.md#a-single-bulb)

### Changed

- **Warm white is 2000 K now.** The preset of the card with this name was one of about 3400 K. That
  one is gone if your lights have whites that are warmer than 2000 K, as IKEA's KAJPLATS with colour
  do. On all other lights, the four whites are those of before, but the first one is called Warm
  white now, and the second one Neutral white.
  [The preset colours](docs/guide.md#the-preset-colours)
- **A new strip is warm white, at 2000 K, and not orange any more.** The same goes for an entry of a
  playlist that names no colour. A strip that you have already keeps its colour.
  [White light](docs/guide.md#white-light)
- **In Runner Random, a strip of 2000 K counts as one for which nobody has chosen a colour.** With
  the palette `Default`, its lights draw from a rainbow then, where all of them had this white
  before. Choose the palette `* Color 1` to have that back.
- **The log does not warn any more of a temperature that none of the lights has.** They show the
  nearest one that they have, as before, and the strip says which one that is.

### Fixed

- **All bulbs of a strip come on in the same white, or in the same colour.** Plain light was
  switched on with one command, in which each bulb had to fade to its colour and to its brightness
  at the same time. So bulbs came on in the colours that an effect had left on them. Those that can
  only fade one thing at a time even stayed like that, while Home Assistant showed the right colour
  for them. Now each bulb gets its colour first, while it is as faint as it can be, and then its
  brightness. A change from an effect to plain light had the same fault, and so had a bulb that came
  back after it had lost its connection. So far, this has only been tried on simulated bulbs.
  [What was wrong](docs/adr/0003-driving-real-lights.md#a-colour-and-a-brightness-at-once)
- **If you choose the colour, the white or the brightness that a strip has already, all bulbs take
  it over.** Nothing happened before, so a bulb that had been set by hand kept its own white. Now it
  is enough to tap the same preset once more. [How that works](docs/guide.md#a-single-bulb)

## 0.10.0 — 30 December 2026

### Added

- **Every bulb can have a colour, a colour temperature and a brightness of its own, right from the
  card.** As long as no effect is playing, tap the name of a bulb in the popup. That opens Home
  Assistant's own dialog for this light, and when you close it, the popup is there again for the
  next one. The strip leaves alone what you have set. While an effect is playing, it drives all
  bulbs, so their names are grey then and a tap does nothing; a long press on the name (or
  Shift+Enter) still opens that bulb's dialog at any time. The slider next to each name works as
  before.
  [How long it lasts](docs/guide.md#a-single-bulb)

### Changed

- **The slider of a bulb has the colour of that bulb now.** It had that of the strip before.

### Fixed

- **The popup of the card always opens at its top.** It used to open as far down as you had scrolled
  the last time.

## 0.9.1 — 29 December 2026

### Fixed

- **Runner Random now gives every lamp that lights up a colour of its own, drawn at random from the
  palette.** It used to draw once per pass, so a spot kept its colour along the strip and only the
  next spot had another one. With a palette of more than two colours, chance can now give two lamps
  in a row the same colour; a palette of two colours still takes turns.
  [What it draws](docs/guide.md#colours-by-chance)

## 0.9.0 — 29 December 2026

### Breaking change

- **Whatever compares the attribute `effect` of a strip with "Runner" or "Dark Runner" is silently
  never true again.** These two effects have new names, so the strip says "Runner Wave" and "Runner
  Dark" now. That concerns templates, conditions and triggers, and also cards that compare the
  effect. There is no error, and nothing in the log. So search your automations and dashboards for
  `effect`, and write the new name there. [How to do that](docs/guide.md#old-names-of-effects)

### Added

- **Runner Random**, a new effect: one spot of light runs along the strip, as in Runner Dark, but
  every spot draws its colour by chance. It draws from the palette that you choose, and never the
  same colour twice in a row. With the palette `Default`, it draws the first or the second colour of
  the strip, or from a rainbow as long as you have not chosen any. So far, it has only been tried on
  simulated lights. [What it draws](docs/guide.md#colours-by-chance)

### Changed

- **Runner is called Runner Wave now, and Dark Runner is Runner Dark**, so that the name of a runner
  says what it does. Nothing else about these two effects has changed.
- **The old names still work, and always will**, wherever you choose an effect: in actions, scripts,
  automations, scenes and playlists, and with `fauxled preview`. After the update, a strip goes on
  with what it was showing, and so does its playlist. Only the list has no old names any more.

## 0.8.0 — 28 December 2026

### Added

- **Dark Runner**, a new effect: one spot of light runs along the strip, and all other lights are
  off. The next spot has the next colour of the palette. It has the same controls as Runner. The
  strip itself stays on all the time. [Native effects](docs/guide.md#native-effects)
- **Christmas**, a palette in green and red. It is the first one of FauxLed's own, and the last one
  in the list. WLED's 73 palettes stay as they are. [How it looks](docs/guide.md#christmas)

### Fixed

- **"Seconds per spot" is honoured now.** At 0.5, each light changes its colour every half a second.
  Before, FauxLed waited until the lights had answered. So bulbs that take 0.6 seconds for that made
  0.7 or 0.8 seconds of it, and a strip of 20 lights was never quicker than two seconds. Now nobody
  waits for a slow answer. [How that works](docs/guide.md#seconds-per-spot). This is what you may
  notice:
  - **An effect can ask for more than your lights or their network can carry.** Then it keeps its
    pace, but now and then a light misses a tick, and what you change can show up to two seconds
    later. If the attribute `ticks_skipped` of the sensor "Fades on time" goes on growing, choose
    more seconds per spot.
  - **No tick is shorter than half a second**, as before, so that nothing flashes too often. And
    every tick lasts a whole number of tenths: a second at a master speed of 1.5 makes 0.7.
  - **"Fades on time" no longer counts a slow answer as late.** It says how many commands were sent
    when they should be. `commands_per_second` is the most that there can be, and Dark Runner needs
    fewer.
  - **This has only been tried on simulated lights so far**, like Dark Runner. On real bulbs, we
    have only tried that a new command in the middle of a fade does no harm.

## 0.7.0 — 28 December 2026

### Breaking change

- **WLED's effects are gone, and so are ten of FauxLed's own.** The list has five effects now:
  Solid, Aurora (native), Aurora 2 (native), Candle and Runner. WLED's need a new colour for every
  bulb ten times a second, and most bulbs answer once or twice. So what you saw was not what WLED
  shows. [What the removed effects did](docs/removed-effects.md)
- **A strip that was showing one of them goes on with Solid.** Its brightness, colours, palette and
  pace stay as they were, and it is on or off as before. In a playlist that was playing, Solid takes
  the place of such an effect for as long. The log says so when Home Assistant starts.
- **An automation, a script or a scene that asks for one of them fails now**, and changes nothing.
  The error is "FauxLed has no effect called L-Rainbow", or whichever name it was. That also goes
  for the names from before the `L-`, such as "Rainbow", which were meant to work for ever.
- **The controls that only WLED's effects had are gone too**: speed, intensity, the custom sliders
  and the checkboxes, with the services `set_intensity`, `set_custom_sliders` and `set_checkboxes`,
  the numbers "Effect speed" and "Effect intensity", and most of their fields in a playlist. There
  is a new number called Intensity, which means something else.
  `fauxled.set_speed` only has the master speed now. For the pace of an effect, set the seconds per
  spot. [What to look for, and what to do instead](docs/guide.md#effects-of-earlier-versions)
- **Every effect that is left suits every strip.** So the attributes `unsuitable_effects` and
  `unsuitable_reasons` are gone. If you have a card or a template that reads them, leave that out.
- **Runner and the auroras are made in another way, and look different.** Every bulb gets one
  command in every tick, and fades until the next one. A rainbow was sent to five real bulbs like
  that, by hand, and was completely smooth. This is what you will notice:
  - **They start at one second per spot instead of four.** A strip keeps the number that it has. But
    an entry of a playlist that names none is four times as fast now. If you want the old pace,
    write `seconds_per_spot: 4` there.
  - **Runner no longer changes the brightness.** It shows six full colours of its palette, equally
    far apart. Dark parts of a palette are as bright as the others, and black gaps are left out. A
    bulb that you have dimmed by itself stays dimmed.
  - **If your pace is too fast for your lights, the effect is slower.** Before, Runner left out some
    of its colours. A tick takes 0.1 seconds for each light of the strip at least, a tenth more than
    your lights take to answer, and never less than half a second.
    [How that works](docs/guide.md#seconds-per-spot)
  - **An effect comes to the lights one by one**, when you choose it. The others stay as they were
    until then.
- **The sensor "Fades on time" has other attributes.** `spots_per_fade`, `palette_knots` and
  `knots_skipped` are gone. `transition` is how long a fade takes, and `ticks_skipped` how many the
  lights have missed.
- **`intensity` in an entry of a playlist means something else.** It was how strong an effect of
  WLED's was, and now it is how sharply the lights change. 128 was in the middle, and makes steps of
  a wave that would glide. So leave it out where you had it.

### Added

- **Candle**, a new effect: the strip flickers like the light of a flame, or every light like a
  candle of its own. It burns in the first colour, and goes towards the second one when it ducks.
  Before 0.5.0, an effect of WLED had this name. An automation that still asks for it gets the new
  one. So far, it has only been tried on simulated lights.
  [The effects](docs/guide.md#native-effects)
- **The number Intensity**, for all effects but Solid, on the page of the strip and in playlists. At
  0, where it starts, a light glides from one colour to the next. The higher it is, the sooner a
  light gets there and rests, and at 255 every change is a snap with a soft edge. In Candle, it also
  is how much the flame flickers. [What it does](docs/guide.md#intensity)

### Changed

- **The self-test takes ten seconds instead of five minutes**, as it has five effects to play. Solid
  goes from red to green to blue in it, so that the test still says how many commands a second your
  bulbs take.
- **The FauxLed card has one slider for the pace**, Seconds per spot. It is not there in Solid. If
  your card has the option `speed_entity`, you can leave it out: it does nothing any more.
- **No effect flashes more than three times a second any more**, whatever its settings are. More
  than that may trigger seizures in people with photosensitive epilepsy.
  [About flashing](docs/guide.md#flashing)

## 0.6.0 — 28 December 2026

### Added

- **The popup of the FauxLed card has a slider for the pace of the effect**, right below the effect.
  For a native effect, it is **Seconds per spot**, and a higher number is slower. For one of WLED's,
  it is **Speed**. It is not there if the effect has neither.
  [What is in the popup](docs/guide.md#the-fauxled-card)
- **The card finds the palette and the direction of a strip whatever they are called.** Before, one
  of them was missing in the popup if you had renamed it, or if Home Assistant had put the name of a
  room in front, as in `select.living_room_shelf_direction`. Should it ever miss one of the numbers
  for the pace, there are two new options for them, `seconds_entity` and `speed_entity`.
- **The popup of the FauxLed card has a row for each bulb**, below the palette, with its name and a
  slider for its own brightness. In plain light, a bulb stays as you have set it. An effect that
  changes the brightness takes it back. [A single bulb](docs/guide.md#a-single-bulb)
- **The strip says which lights it has**, in the new attribute `members`, for cards and templates of
  your own.

## 0.5.1 — 27 December 2026

### Changed

- **The FauxLed card looks and works like Home Assistant's own for a light.** The tile is as tall as
  the ones next to it, with its slider in the same place.
  [How to use it](docs/guide.md#the-fauxled-card)
  - **A tap on its icon switches the strip on or off.** Before, it opened the popup. Hold the icon
    for half a second for that, or tap anywhere else on the tile.
  - **The popup shows one control at a time**: a large slider for the brightness, the colour wheel or
    the colour temperature. The dots below it choose which, and the popup begins with what the strip
    is showing.
  - **Eight preset colours**, the same as in Home Assistant's dialog: four whites and four colours.
  - **Effect, Palette and Direction have the same shape.** The box of the palette shows the colours
    of the one that is on, also while its list is closed.

### Fixed

- **The tile of the card had no margins in some themes**: its icon was at the very edge, and its
  slider went from one side to the other. That happened in themes that write the width of the border
  as `0` instead of `0px`.

## 0.5.0 — 27 December 2026

### Breaking change

- **Whatever compares the attribute `effect` of a strip with an old name, such as "Aurora", is
  silently never true again.** The strip says "L-Aurora" now, because WLED's effects have
  [new names](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/guide.md#the-two-families-of-effects).
  That concerns templates, conditions and triggers, and also cards that compare the effect. There is
  no error, and nothing in the log. So search your automations and dashboards for `effect`, and
  write the new name there.
  [How to do that](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/guide.md#old-names-of-effects)

### Added

- **The FauxLed card**, for dashboards. The tile says what a strip is doing, and has a slider for
  its brightness. A tap on it opens the colour, the colour temperature, all effects, and **all
  palettes with their colours**. It comes with FauxLed, so there is nothing else to install: edit a
  dashboard, and search for FauxLed under **Add card**. So far, it has only been tried on simulated
  lights. [How to use it](docs/guide.md#the-fauxled-card)
- **Two attributes for cards and templates**: `gradients` of the list of palettes has the colours of
  every palette, and `unsuitable_reasons` of a strip says why an effect does not suit its lights.
- **Thirteen native effects**, for bulbs that answer slowly. They are FauxLed's own, and made of
  fades instead of frames: a light is told a colour and how long to take, and does the rest by
  itself. Eight lights get 1.5 commands a second in Runner, and 80 in L-Rainbow. They come right
  after Solid in the list. So far, they have only been tried on simulated lights.
  [How they work](docs/guide.md#native-effects)
  - Light that runs along the strip: **Handover** hands it on from lamp to lamp, **Trail** leaves a
    tail behind it, and **Curtain** leaves every light in a new colour.
  - Waves: **Runner** in the colours of a palette, **Swell** in brightness alone, and **Tide** in
    warm and cool white, for lights whose white can be adjusted.
  - Quiet light: **Weather**, in which every light wanders through the palette, **Embers**, which
    glow here and there, **Horizon**, a single sunrise, **Duet**, two colours that swap on two to
    eight lights, and **Spread**, a palette that stands still.
  - **Aurora (native)** and **Aurora 2 (native)**, which are soft northern lights. WLED's own effect
    Aurora is still there, as L-Aurora.
- **Softness, Depth and Width** on the same page, and in playlists: how gently a light changes, how
  dark it gets between two crests, and how many lights a swell or a tail covers. Each of them is
  unavailable while an effect is on that has no use for it.
- **Effects that do not suit a strip are refused, and FauxLed says why**: Tide on lights without an
  adjustable white, and Duet on more than eight. The new attribute `unsuitable_effects` of the strip
  names them, and "Next effect" leaves them out.
- **The sensor "Fades on time"** says how well the lights keep up with a native effect. It also has
  its actual pace, how many colours of the palette it uses, and how many commands a second it needs
  and really sends. The diagnostics have the same numbers for each light.
- `fauxled list` has the native effects, and `fauxled preview` draws them, with an option for each
  of their controls, such as `--seconds-per-spot` and `--direction`.

### Changed

- **The names of WLED's effects begin with `L-`**: Rainbow is L-Rainbow in the list now. The `L-`
  stands for "legacy", and says that an effect is made of frames, which only fast lights can follow.
  The effects themselves are still WLED's, and exactly what they were. Solid and the native effects
  have no prefix.
- **The old names still work, and always will**, wherever you choose an effect: in actions, scripts,
  automations, scenes and playlists, and with `fauxled preview`. "Rainbow" shows L-Rainbow. After
  the update, a strip goes on with what it was showing. Only the list has no old names any more.
- `fauxled list` has the families in the order of the list in Home Assistant. With `--json`, every
  effect has the name in that list as `shown`. So has
  [`parity.json`](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/src/fauxled/data/parity.json),
  which now has the native effects too, and the `family` of each effect.

## 0.4.0 — 27 December 2026

### Added

- **Native effects: Handover, Runner and Spread**, for bulbs that answer slowly. They are FauxLed's
  own, and made of fades instead of frames: a light is told a colour and how long to take, and does
  the rest by itself. In Runner, a wave of colours runs along the strip. In Handover, one light is
  handed on from lamp to lamp. Spread lays the palette along the strip and stands still. Eight
  lights get two commands a second in Runner, and 80 in Rainbow. So far, native effects have only
  been tried on simulated lights. They come right after Solid in the list.
  [How they work](docs/guide.md#native-effects)
- **Seconds per spot and Direction** on the page of the strip, for native effects. The first is how
  long a colour takes from one light to the next, and the second whether it runs forward, backward,
  from the center, from the ends, or back and forth. Entries of a playlist can have both.
- **The sensor "Fades on time"** says how well the lights keep up with a native effect. It also has
  its actual pace. The diagnostics have the same numbers for each light.
- `fauxled list` has the native effects, and `fauxled preview` draws them, with
  `--seconds-per-spot` and `--direction`.

### Changed

- While a native effect is on, the frame rate, the delivery mode and the sensor "Tick rate" are
  unavailable: such an effect has no frames, and always waits for its lights. With all other
  effects, everything stays as it was.

## 0.3.0 — 26 December 2026

### Added

- **A delivery mode for each strip: Readback or Send only.** In Readback, a light gets its next
  command once it has answered the last one, as before. With the new list "Delivery mode" on the
  page of the strip, you can try what happens without that wait. FauxLed then no longer notices if a
  light falls behind. With Matter, Hue and ZHA it should make no difference, because Home Assistant
  itself waits there. [What both modes do](docs/guide.md#delivery-mode)
- The self-test and the diagnostics also say how many commands Home Assistant `accepted`. In Send
  only, that is all that is known, and `answered` is empty in the report of a self-test.
- `tools/bench_lights.py` can measure in either mode, with `--delivery-mode`.
  [Benchmarks.md](Benchmarks.md) says which one a row is about.

### Changed

- **The slider Frame rate goes up to 60 frames a second** (it went to ten), for tests. Ten is still
  what a strip starts at and what the guide recommends; above ten, far more is asked of a light
  than it usually answers, and the work grows with it. A frame is one command per light.

### Fixed

- The self-test no longer takes a late report for an answer. If a light reports its state late, as
  one with ESPHome or MQTT may, a second test right after the first said that it was twice as fast
  as it is.

## 0.2.0 — 25 December 2026

### Added

- **Colour temperature, next to colour.** If the lights of a strip have both, as IKEA's KAJPLATS
  with colour do, the dialog of the strip now has a slider for the temperature too. It makes the
  strip plain white light, which the lights show with their own white LEDs.
  [How that works](docs/guide.md#white-light)

### Changed

- **On such a strip, a colour temperature ends the effect.** Until now, an action with one gave the
  effect another first colour, and the lights mixed that white from colours. To have an effect in a
  white, give both in one action.

### Fixed

- **Solid is on top of the list of effects**, and the others follow by name. The next and the
  previous effect, `fauxled list` and the gallery go by the same list.
- **Ten effects take WLED's own default palette**: Aurora, Fireworks, Fireworks 1D, Pacifica,
  PS Chase, PS 1D Balance, PS Hourglass, PS Starburst, Shimmer and Tetrix now use the palette that
  WLED's metadata names for them, where they went by a guess before.
- A strip of white lights says the very temperature that you set. It was a few kelvins off.

## 0.1.0 — 25 December 2026

### Added

- **The self-test can play only some effects, and for longer**, with its new fields `effects` and
  `duration`. Its report now names the effects that a light failed, and counts the frames that were
  skipped.
- **[Benchmarks.md](Benchmarks.md)**, for the frame rates that real bulbs reach. Those who change
  FauxLed can try it on their own lights and add them with `tools/bench_lights.py`.

### Changed

- **Every release now says what is new**, on GitHub and where HACS offers the update. Until now,
  there was only a link to the list of commits.

### Fixed

- The self-test no longer counts the answer to a command from before it began.

## 0.0.1 — 25 December 2026

The first release.

### Added

- **A strip from the lights you have.** Any mix of lights that Home Assistant can dim behaves as one
  WLED strip, one light for each pixel. Pick the lights and put them in order; there is nothing else
  to set up.
- **135 of WLED's 165 strip effects**, 11 of its particle systems among them, and all 73 palettes,
  under WLED's names and with WLED's defaults.
  [All effects](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/parity.md)
- **A light like any other.** The strip works in dashboards, scenes, scripts and automations. Its
  brightness belongs to you: no effect changes it.
- **Every control of WLED's effects.** There are services for speed, intensity, palette, all three
  colours, the custom sliders and the checkboxes, and sliders and a list for those that mean the
  same in every effect. The master speed makes the whole strip faster or slower without a jump.
- **Playlists**, which show effects one after another, each for a while and with its own controls,
  and services for the next and the previous effect.
- **Smooth on slow lights.** Every light gets its own pace, and one that is slow, lost or refuses
  commands does not hold up the others. Single lights can be dimmed or told to do without fades.
- **A frame rate that you can lower**, for a slow server or a slow radio network.
- **Nothing is lost at a restart.** Effect, controls and playlist go on where they were.
- **Ways to see what is going on:** a self-test that plays every effect, five diagnostic sensors,
  and a file for bug reports without names in it.
- **Pictures of effects without a light**, with the command `fauxled preview`.

### Before you use it

- Some effects flash. [Which ones, and when they flash too often](docs/guide.md#flashing)
- Home Assistant stores every change of every light and every command, 2 GB a day for a strip of
  eight, unless you [tell it not to](docs/guide.md#keep-the-lights-out-of-the-history).
- FauxLed is tested with simulated lights and, on 25 December 2026, on five IKEA KAJPLATS spots in
  Home Assistant: the self-test passed all 135 effects. Those bulbs answer in about 0.6 s, so most
  frames are dropped and the strip runs at about two frames a second on them.
