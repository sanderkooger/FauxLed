# ADR 0023: each bulb by itself

Date: 27 December 2026 · Status: accepted · Scope: a single light of a strip, in the popup of the
card. This amends the popup of [ADR 0022](0022-a-card-like-home-assistants-own.md).

*Amended on 28 December 2026:* Swell and L-Breathe are removed
([ADR 0024](0024-the-legacy-family-is-removed.md)). The auroras change the brightness too, and so
does Candle. Runner, which is called Runner Wave now, did in most palettes up to 0.6.0. Since then,
it leaves the brightness of a bulb alone ([ADR 0025](0025-the-tick-model.md)). Runner Dark and
Runner Random switch bulbs on and off ([ADR 0027](0027-the-pace-you-set.md#dark)).

*Amended on 29 December 2026:* This was about the brightness only. Since then, each bulb can have
its own colour and colour temperature too, in [Home Assistant's own dialog](#the-dialog-of-a-bulb),
as long as no effect is playing.

*Amended on 30 December 2026:* [The row of a bulb](#the-row-of-a-bulb) begins with a lightbulb that
shows whether the bulb is on. And whoever chooses the colour of the strip
[once more](#the-same-once-more) makes all bulbs equal again.

*Amended on 30 December 2026, after version 0.11.0:*
[A tap on that lightbulb](#a-tap-on-the-lightbulb) switches the bulb on or off. In 0.11.0, it opened
the dialog, like a tap on the name.

## Decision

1. **The popup has a row for each bulb**, right below the palette: a lightbulb that switches it and
   shows whether it is on, its name, and a thin slider for its brightness. *(Amended on 30 December
   2026: up to 0.10.0, there was no lightbulb, and in 0.11.0, it switched nothing.)*
2. **The row belongs to the bulb and not to the strip.** The bulbs are lights of Home Assistant
   already. So for the slider, the card calls `light.turn_on` with a `brightness_pct` for the bulb
   itself, as Home Assistant's own dialog would, and for the lightbulb `light.toggle`.
   FauxLed has no new service. *(Amended on 31 December 2026: a bulb that is off gets a plain
   `light.turn_on` [before that](#in-the-popup).)*
3. **The strip says which bulbs it has**, in its attribute `members`.
4. **An effect has the last word on whatever it changes.** Nothing remembers what was set by hand.
5. **A tap on the lightbulb switches the bulb, and a tap on the rest of the row opens Home
   Assistant's own dialog for it.** The dialog has the colour, the colour temperature and whatever
   else this light can do. Both work also while an effect plays; the effect has the last word (4).
   *(Added on 29 December 2026. Amended on 29 December 2026: a long press opens that dialog at any
   time, also while an effect is playing. Amended on 30 December 2026: the lightbulb, and no
   condition on the effect.)*
6. **What somebody chooses for the strip is told to all of its bulbs**, even if the strip has it
   already. *(Added on 30 December 2026.)*

## Why no service of our own

| Instead | Why not |
|---|---|
| A service such as `fauxled.set_member_brightness` | It would do what `light.turn_on` does. Automations, voice assistants and other cards know that one already. |
| A level for each bulb that the strip keeps, and multiplies with its own | That is what the [calibration](../guide.md#options) is for. A second one would have to be saved, shown and reset, and nobody could tell the two apart. |
| Stopping an effect as soon as somebody changes a bulb | FauxLed would have to tell a change by hand from a late answer to its own command. A wrong guess would end the effect. |

## The row of a bulb

*Added on 30 December 2026.* Sander asked for "a lightbulb icon to show if spot is on or off too",
with "the same layout" as Home Assistant's own cards if possible, for a "long press action on bulb",
and for a "press action on name and slider". So a row has three parts, from left to right:

| Part | What it shows | A short press | A long one |
|---|---|---|---|
| Lightbulb | on, in the colour of the bulb; off, in grey; or pale, without a connection | [switches the bulb](#a-tap-on-the-lightbulb) | opens [the dialog](#the-dialog-of-a-bulb) at any time |
| Name, and the rest of the row | which bulb it is | opens the dialog | the same |
| Slider | the brightness, in the colour of the bulb | sets the brightness | the same |

These are its measures. We have compared them in the frontends of 2026.12.3 and 2026.2.3:

| In pixels | Home Assistant | The row |
|---|---|---|
| From one row to the next | 48, in a list of entities | the same |
| Lightbulb | a circle of 36 with a drawing of 24, on the tile of a light | the same |
| Where a finger hits it | 48 by 48 | the same |
| From there to the name | 10 on the tile, 16 in a list | 10 |
| Name | one line | up to two. Bulbs of one kind have names that begin alike, and the end is what tells them apart. |

- **The two buttons do not overlap.** That of the name begins where a finger does not hit the
  lightbulb any more, and goes on to the end of the row, below the slider. So no part of the row
  does nothing, and the slider never opens the dialog.
- **On a keyboard**, the order is lightbulb, name, slider.
- **For a screen reader**, the lightbulb is a switch that is on or off, like the icon on the tile.
  It is called "Spot 1: switch on or off, hold for its own card". The name is a button for a dialog,
  called "Spot 1: all controls". A bulb without a connection cannot be switched, so its lightbulb
  only says "Spot 1: hold for its own card".

| Instead | Why not |
|---|---|
| A lightbulb that opens the dialog too, as in 0.11.0 | That is what the name is for. On Home Assistant's own tile, and on the one of the strip, a tap on the icon switches the light. We had thought that a long press which ends too early would then switch the bulb off, next to the name. It does, and another tap brings the bulb back as it was. |
| A lightbulb that only shows something | Sander wants to press it. On the tile of the strip, it is a button as well. |
| Home Assistant's own row or tile for each bulb | No card [is promised any of its elements](0021-a-card-without-dependencies.md#why), and they would not look the same in every version. |

### A tap on the lightbulb

*Added on 30 December 2026, after version 0.11.0.* We had asked Sander whether a tap should switch
the bulb, as on Home Assistant's own tile. The answer: "Tap is on off, long press brings up bulb
card."

| While | A tap on the lightbulb |
|---|---|
| any time, also while an effect is playing | calls `light.toggle` for this light, and nothing else. An effect takes the bulb back over with its next command. |
| Home Assistant cannot reach the bulb | does nothing. The lightbulb is pale, and disabled for a screen reader. |

- **The popup stays open**, so that one can go on with the next bulb.
- **The bulb decides how bright it comes on**, because the card does not say. Most lights go on
  where they were. In plain light, two taps bring back what the bulb had before. After Runner Dark
  and Runner Random, it can be [too faint to see](#left-open).
- **During an effect, the lightbulb is not marked as disabled**, because it has to go on showing what
  the bulb does and can still be pressed.
- **Home Assistant's own tile does not send `light.toggle`**, but `light.turn_on` or
  `light.turn_off`, whichever is not what the page shows. For one tap, that comes to the same. To a
  light without a connection, it sends `light.turn_off`, which reaches nobody. We send what the icon
  on the tile of the strip sends.
- **A finger that slips away switches nothing**, which is
  [stricter than Home Assistant's own tile](0022-a-card-like-home-assistants-own.md#a-short-press-and-a-long-one).

## The dialog of a bulb

*Added on 29 December 2026, and amended on 30 December for the lightbulb.* Two buttons of the row
open Home Assistant's own dialog for the light, its name and its lightbulb:

| On the row | The card |
|---|---|
| A press of less than 500 ms on the name, the space bar or Enter | closes the popup, and has Home Assistant open the dialog. It works also while an effect plays. |
| A press of 500 ms on the name or on the lightbulb, Shift+Enter or the menu key | opens the dialog at any time |
| A finger that slips away, or scrolls the popup | does nothing, and does not switch the bulb either |

The long press is that of
[the icon on the tile](0022-a-card-like-home-assistants-own.md#a-short-press-and-a-long-one). The
dialog comes while the finger is still down, and lifting it switches nothing. When the dialog is
closed, the popup comes back as it was, with the focus on the button that has opened it.

| Instead | Why not |
|---|---|
| A wheel and a slider for the temperature of each bulb in the popup | They would be a second copy of a dialog that everybody knows. Home Assistant's own knows what each light can do, and the favourite colours that somebody has chosen for it. |
| Hiding the button while an effect plays | It would hide what is still useful: looking, and what outlasts the effect. An effect paints over what one changes within a second, so the effect has the last word; the press is not swallowed. |
| To leave the popup open below the dialog | It would cover it in Home Assistant 2026.2.3. A browser shows its own `<dialog>` above everything else on the page, and what is behind cannot be used. In 2026.12.3, Home Assistant's dialog is one too, and lies above. |
| To leave the popup closed afterwards | Whoever sets one bulb mostly sets the next one too. In 2026.12.3, Home Assistant's own dialog for a group leads from there to each light, and has an arrow back. |

- **"No effect" is what the light says in `effect`**: "Solid", or nothing while it is off.
- **For a bulb without a connection, the dialog opens too**, as on Home Assistant's own cards. It
  says since when the bulb has been gone.
- **ADR 0021 says [which events that takes](0021-a-card-without-dependencies.md#two-events)**, and
  what happens without them.

## What the strip tells the card

`light.shelf` has the attribute `members`, with the lights in the order of the strip:

```json
[
  {"entity_id": "light.spot_1", "name": "Spot 1"},
  {"entity_id": "light.spot_2", "name": "Spot 2"}
]
```

- **The name** is the one that Home Assistant shows, and follows it when somebody changes it. A light
  that has had no state since the start has its entity ID there. One that goes away keeps its name.
- **There is no brightness in it.** The card reads that from the state of the bulb, which Home
  Assistant sends to every page anyway. Otherwise, the state of the strip would change with every
  frame.
- **The history leaves it out**, like the other lists.

## Who has the last word

The strip sends a light only what is different from what it was told last (S5, S7). It does not look
at what the light shows. So nobody had to change how lights are driven, and this follows:

*Amended on 31 December 2026:* Since then it does look, but only whether a light has done what it
was told last ([ADR 0003](0003-driving-real-lights.md#what-a-light-says-that-it-shows)). So it has
to know what was set by hand. Home Assistant gives every action a context, and says in every new
state from which one it comes. If that is an action for a light of the strip, and not one of the
strip itself, somebody has set the light by hand. That can also be an automation, a scene, or an
action for a whole room. What was set like that is not compared any more, and all that is said here
stays as it was. While the strip is off, a light that was switched on like that stays on. One that
comes on in any other way is
[switched off again](0003-driving-real-lights.md#off-is-the-last-word).

| The strip | A bulb that is dimmed by hand | A bulb that is switched off by hand |
|---|---|---|
| is off | is on at that brightness, and stays on | is off |
| shows plain light, or an effect that stands still | stays like that | stays off |
| runs an effect that changes the brightness, such as Swell or L-Breathe | gets the brightness of the effect with its next command | comes on again with that command |
| runs an effect that changes only colours | goes on in the colours of the effect, and **keeps its brightness** | comes on again with the next colour |

The last row is not quite "the effect wins". S5 has asked for it since the beginning: what an effect
does not change is not sent, so that no frame overwrites a brightness that somebody has chosen.

*Added on 29 December 2026:* A colour or a white that was set by hand is treated in the same way,
and nothing had to be changed for that either. Plain light leaves it alone, whatever the bulb
reports and however often. The strip sends a brightness and a colour each by itself, so another
brightness of the strip leaves every bulb its own colour, and another colour leaves it its own
brightness. When an effect begins, it tells every light everything. After that, the colour is one of
the effect again with the next one that it sends. Only Candle sends none, as long as its flame has a
single colour. `tests/ha/test_members.py` has a test for each of these.

In every row, this ends when the strip has something new for the bulb:

- another brightness of the strip, which is for all of its bulbs, or another colour, *(since 30
  December 2026)* or [the same once more](#the-same-once-more),
- the strip being switched off, or off and on again,
- a bulb that was unavailable and comes back, or that has refused a command. It is told everything.
- a restart of Home Assistant, and another [delivery mode](0011-readback-or-send-only.md) or other
  options of the strip. Every bulb is told everything then, because nobody knows what it shows.

### The same once more

*Added on 30 December 2026.* Somebody chooses for the strip the colour, the white or the brightness
that it has already, such as the preset with the ring. Up to version 0.10.0, nothing happened then,
because for the strip that is nothing new. So a bulb that somebody had set by hand kept its own
white, and so did one that had lost its power for a moment and come back in the white that it has
for that. Now all bulbs are told again, as a light group of Home Assistant does it.

- **They are told what was chosen, and nothing else.** So each bulb keeps its own brightness if
  somebody chooses the same white, and its own colour if somebody chooses the same brightness.
- **The colour comes at once**, because nobody knows from which one the bulb would fade.
- **Without a colour and a brightness**, `light.turn_on` still leaves the bulbs alone. So does
  choosing Solid once more.
- **An effect takes no notice.** It tells its bulbs something all the time.
- **Nobody compares.** A bulb that was set by hand stays like that until somebody chooses something
  for the strip. The strip cannot tell that from a mistake. *Amended on 31 December 2026:* it can
  now, [if the hand used Home Assistant](#who-has-the-last-word), and only corrects what a bulb has
  not done. A bulb that was set by hand still stays as it is.

## The low end

**The brightness that a bulb is told is the one that was asked of the strip, from 1 to 255.** In plain
light at full value, on a bulb without a calibration, 1 arrives as 1: there is no gamma, no floor and
no other scale, just as if `light.turn_on` had been called for the bulb itself. While the strip fades
there, the steps on the way have other values, and the last one has this. Only a dark colour, a
colour on a white bulb, an effect or a calibration makes it less, and never less than 1, because 0
would switch the bulb off ([ADR 0003](0003-driving-real-lights.md#darkness)).

## In the popup

- **The slider is the thin one** of [the pace](0022-a-card-like-home-assistants-own.md#a-thin-slider),
  with the same measures. It is one call, when the finger lifts or the key is let go.
- **At the very left, the bulb switches off**, as the strip does with the large slider. A bulb that is
  off has a grey handle there, and comes on at whatever one chooses.
- **A bulb that is off comes on by itself first.** *(Added on 31 December 2026.)* It is told how
  bright it has to be once it says that it is on, or a second after it has answered. Some bulbs
  [lose a brightness](0003-driving-real-lights.md#on-first) that they get while they are off. If one
  chooses again in the meantime, only the last choice is sent, and a bulb that refuses to come on
  gets nothing more.
- **A bulb without a connection** has a pale slider that does nothing. One that Home Assistant does
  not know any more has no row.
- **While an effect dims the bulbs**, the sliders move with what the bulbs report.
- **The slider has the colour that the bulb reports.** One that is as good as white has the colour
  of the theme for a light, as the icon on the tile. *(Amended on 29 December 2026: all rows had the
  colour of the strip before, also next to a bulb with a colour of its own.)*
- **A strip of an older FauxLed** has no `members`, and then there are no rows.

## Left open

- **Real bulbs.** The rows have only been used with simulated lights. *(Amended on 29 December 2026:
  they were in the frontends of 2026.12.3 and 2026.2.3 then, with a mouse and the keyboard in
  Chromium and Firefox, and with a finger in Chromium. A colour that was chosen in Home Assistant's
  dialog stayed, and the strip told that bulb nothing. Before, nobody had looked at the rows in Home
  Assistant. Amended on 30 December 2026: the rows of version 0.11.0 were tried in the same way,
  with a lightbulb that opened the dialog. That it switches the bulb now, and that a finger which
  slips away does nothing, was only tested on
  [the page that is made up](0021-a-card-without-dependencies.md#how-it-is-tested), and in no
  browser yet. Real bulbs and Safari are still missing.)*
- **Long strips.** There is a row for every light, however many there are, and Direction comes below
  them.
- **Groups.** If a light of the strip is a group, it has one row for all of its bulbs.
- **The same once more.** Somebody chooses for the strip what it shows already, to make all bulbs
  equal again. Nothing happens, because for the strip that is nothing new. A light group of Home
  Assistant would tell all of its lights again. Switching the strip off and on helps. *Settled on 30
  December 2026:* [all bulbs are told again](#the-same-once-more).
- **A lightbulb that switches.** On Home Assistant's own tile, a tap on it does. Here, a tap opens
  the dialog, for the reasons above. If people miss the other one, it is easy to have. *Settled on
  30 December 2026:* [a tap switches the bulb](#a-tap-on-the-lightbulb).
- **A bulb that comes on too faint.** Runner Dark and Runner Random fade a light to a brightness of
  1 and [then switch it off](0027-the-pace-you-set.md#dark). If somebody switches the strip off
  after that, and then one of its bulbs on, that bulb comes on at 1. So it does for Home Assistant's
  own tile, which does not say how bright either. We have only seen that on simulated lights, and a
  real one may remember another brightness. The slider helps. If that is not enough, the card could
  say how bright, or the strip could leave its bulbs with another brightness.
