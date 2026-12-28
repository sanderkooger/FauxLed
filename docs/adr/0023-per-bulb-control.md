# ADR 0023: each bulb by itself

Date: 27 December 2026 · Status: accepted · Scope: the brightness of a single light of a strip, in the
popup of the card. This amends the popup of [ADR 0022](0022-a-card-like-home-assistants-own.md).

*Amended on 28 December 2026:* Swell and L-Breathe are removed
([ADR 0024](0024-the-legacy-family-is-removed.md)). The auroras change the brightness too, and so
does Candle. Runner, which is called Runner Wave now, did in most palettes up to 0.6.0. Since then,
it leaves the brightness of a bulb alone ([ADR 0025](0025-the-tick-model.md)). Runner Dark and
Runner Random switch bulbs on and off ([ADR 0027](0027-the-pace-you-set.md#dark)).

## Decision

1. **The popup has a row for each bulb**, right below the palette: its name, and a thin slider for
   its brightness.
2. **The slider belongs to the bulb and not to the strip.** The bulbs are lights of Home Assistant
   already. So the card calls `light.turn_on` with a `brightness_pct` for the bulb itself, as Home
   Assistant's own dialog would. FauxLed has no new service.
3. **The strip says which bulbs it has**, in its attribute `members`.
4. **An effect has the last word on whatever it changes.** Nothing remembers what was set by hand.

## Why no service of our own

| Instead | Why not |
|---|---|
| A service such as `fauxled.set_member_brightness` | It would do what `light.turn_on` does. Automations, voice assistants and other cards know that one already. |
| A level for each bulb that the strip keeps, and multiplies with its own | That is what the [calibration](../guide.md#options) is for. A second one would have to be saved, shown and reset, and nobody could tell the two apart. |
| Stopping an effect as soon as somebody changes a bulb | FauxLed would have to tell a change by hand from a late answer to its own command. A wrong guess would end the effect. |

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

| The strip | A bulb that is dimmed by hand | A bulb that is switched off by hand |
|---|---|---|
| is off | is on at that brightness, by itself | is off |
| shows plain light, or an effect that stands still | stays like that | stays off |
| runs an effect that changes the brightness, such as Swell or L-Breathe | gets the brightness of the effect with its next command | comes on again with that command |
| runs an effect that changes only colours | goes on in the colours of the effect, and **keeps its brightness** | comes on again with the next colour |

The last row is not quite "the effect wins". S5 has asked for it since the beginning: what an effect
does not change is not sent, so that no frame overwrites a brightness that somebody has chosen.

In every row, this ends when the strip has something new for the bulb:

- another brightness of the strip, which is for all of its bulbs,
- the strip being switched off, or off and on again,
- a bulb that was unavailable and comes back, or that has refused a command. It is told everything.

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
- **A bulb without a connection** has a pale slider that does nothing. One that Home Assistant does
  not know any more has no row.
- **While an effect dims the bulbs**, the sliders move with what the bulbs report.
- **A strip of an older FauxLed** has no `members`, and then there are no rows.

## Left open

- **Real bulbs, and a browser.** The rows have only been written with tests on simulated lights and
  a made-up page. Nobody has looked at them in Home Assistant yet.
- **Long strips.** There is a row for every light, however many there are, and Direction comes below
  them.
- **Groups.** If a light of the strip is a group, it has one row for all of its bulbs.
- **The colour of a single bulb.** Its own dialog in Home Assistant has that.
