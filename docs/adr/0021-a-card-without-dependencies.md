# ADR 0021: a card of our own, without dependencies

Date: 27 December 2026 · Status: accepted · Scope: the card for dashboards, how a browser gets it,
and what the integration tells it. This amends H7, which left a card out of v1.

*Amended on 28 December 2026:* [ADR 0024](0024-the-legacy-family-is-removed.md) has removed
`unsuitable_reasons`, because every effect suits every strip now. A list has nothing pale in it any
more.

*Amended on 29 December 2026:* The card opens Home Assistant's own dialog for a bulb now
([ADR 0023](0023-per-bulb-control.md#the-dialog-of-a-bulb)). That takes [two events](#two-events).

## Decision

1. **FauxLed brings a card**, `custom:fauxled-card`: a tile like Home Assistant's own for a light,
   and a popup with brightness, colour, colour temperature, effect, palette and direction.
   [ADR 0022](0022-a-card-like-home-assistants-own.md) says how they look, and what a finger does on them.
2. **It is one file of plain JavaScript**, `www/fauxled-card.js` in the integration. It has no
   dependencies, and nothing builds it: a browser loads the file that is in the repository.
3. **It uses what Home Assistant documents for cards**, and the variables of its themes. There are
   three exceptions: one [for older versions](#home-assistant-before-202611), since 27 December 2026
   [the list of entities](#which-entities-belong-to-a-strip), and since 29 December 2026
   [two events](#two-events).
4. **The integration serves the file and has every page load it.** Nobody has to add a resource.
5. **The strip says what the card cannot know**: what each palette looks like, in the attribute
   `gradients` of the list of palettes, and why an effect is refused, in `unsuitable_reasons` of the
   light.
6. **All that the card does are ordinary actions**, such as `light.turn_on`. So it can do nothing
   that an automation cannot, and a strip works just as well without it.

## Why

Home Assistant's own tile and dialog for a light have its brightness, its colour and its effect. But
what an effect looks like is mostly up to the palette, and that is a list of 73 names on another
page. None of them says which colours it has.

| Instead | Why not |
|---|---|
| A library for elements, such as Lit | It would have to be built into the file, or fetched from somewhere. One tile and one popup can do without. |
| Elements of Home Assistant, such as `ha-card` and `ha-icon` | A card is not promised any of them. They change with a release, and some are only there once Home Assistant itself has used them. So the card draws its icons, and does not know names like `mdi:lightbulb`. |
| The palettes in the card | That would be a second copy of `palettes.json`, which somebody has to keep up to date. And what `* Colors Only` looks like depends on the strip. |
| A dot for each light | A long strip has more lights than a tile has room for. A gradient fits any number. |
| Intensity, softness, the master speed and the others in the popup | They stay on the page of the strip for now. The popup has what one changes together with the effect. *(Amended on 27 December 2026: speed and seconds per spot were in this row too. They are [in the popup](0022-a-card-like-home-assistants-own.md#the-pace-of-the-effect) now.)* |

## What the card uses of Home Assistant

| What | For |
|---|---|
| `setConfig()`, `hass.states` and `hass.callService()` | everything it shows and does |
| `hass.formatEntityState()` and `hass.formatEntityAttributeValue()` | states and numbers as the user has set them. Without these, it shows them as they are. |
| `hass.entities` | [which entities belong to a strip](#which-entities-belong-to-a-strip) |
| the events `hass-more-info` and `dialog-closed` | [the dialog of a bulb](#two-events), and the way back from it |
| `getCardSize()` and `getGridOptions()` | its place on a dashboard |
| `window.customCards`, `getStubConfig()` and `getConfigForm()` | the list of cards and the visual editor |
| variables such as `--ha-card-background`, `--primary-color` and `--ha-font-family-body` | its looks. Behind each of them is what it is without a theme. |

What an entity does not say is left out, and nothing is an error: a part without an entity is
hidden, and so are the wheel and the temperature on lights that have no such thing.

### Which entities belong to a strip

*Amended on 27 December 2026.* Besides the light and
[its bulbs](0023-per-bulb-control.md), the popup changes up to four entities: the palette, the direction, the seconds per spot and the speed. At first, the card only knew their usual
IDs, such as `select.shelf_palette` for `light.shelf`. But from 2026.8 on, Home Assistant puts the
name of the room in front of the ID of a new entity, and leaves those alone that are there already.
So a strip that has got a new entity with an update may have `select.living_spots_palette` and
`select.living_room_living_spots_direction`, and then its popup had no direction.

For each of the four, the card takes the first of these that there is:

| | The entity | For the speed of `light.shelf` |
|---|---|---|
| 1 | that the configuration names | whatever is in `speed_entity` |
| 2 | with the usual ID, unless it is on another device than the light | `number.shelf_effect_speed` |
| 3 | on the device of the light, with the `translation_key` that the integration gives to this kind, or else with an ID that ends like the usual one | `number.living_room_shelf_effect_speed`, or `number.tempo` |
| 4 | if nobody knows the device: whose ID ends with the whole of the usual one | `number.living_room_shelf_effect_speed` |

If several fit, it is the first one by the alphabet, so it is always the same one. Step 4 is a guess
by the name. So it leaves out what also fits a light with a longer name: next to `light.room_shelf`,
the entity in the table belongs to that one.

The device and the `translation_key` come from `hass.entities`. The documentation for cards does not
have that, but both 2026.2.3 and 2026.12.3 do. If it ever goes away, steps 1, 2 and 4 are still
there.

### Two events

*Added on 29 December 2026.* Home Assistant opens the dialog of an entity for whoever asks with an
event, and says with another one that a dialog is closed:

| Event | From | What is in it |
|---|---|---|
| `hass-more-info` | the card, to Home Assistant | `{ entityId: "light.spot_2" }` |
| `dialog-closed` | Home Assistant, to the whole page | `{ dialog: "ha-more-info-dialog" }` |

- **The first one is what Home Assistant's own cards send.** Its documentation has something else
  for cards, which is `hass-action` with the configuration of a tap. That ends in the same event.
- **It has to come from the card itself**, with `bubbles` and `composed`. Home Assistant listens on
  its outermost element, `home-assistant`, and a card is inside of several others. What somebody
  sends to `window` never gets there. We have read that in 2026.2.3 and 2026.12.3, and tried it in
  both.
- **The second one is documented nowhere**, but both versions send it, however one closes the
  dialog. The popup comes back with it. If it ever goes away, the popup stays closed and one has to
  tap the tile again. Nothing else depends on it.
- **The popup only waits for this one dialog.** Another one that was opened from there does not
  count. If any card asks for the next dialog, if somebody opens the popup by hand, or if the card
  goes away, it does not wait any longer. Otherwise it could come up hours later, over something
  else.

## What the strip tells the card

`select.shelf_palette` has the attribute `gradients`, with every palette by its name:

```json
{
  "Default": null,
  "* Colors 1&2": [[0, 1], [85, 1], [170, 2], [255, 2]],
  "Sunset": [[0, 181, 0, 0], [22, 218, 85, 0], [51, 255, 170, 0], [85, 211, 85, 77]]
}
```

| In the list | Means |
|---|---|
| `[position, red, green, blue]` | this colour, at a position from 0 to 255 |
| `[position, n]` | the strip's own colour 1, 2 or 3 at this position. The light has them in `colors`, so the drawing follows them. |
| `null` instead of a list | There is nothing to draw. `Default` is another palette for every effect, and `* Random Cycle` keeps changing. |

Sunset has seven of these stops in reality; the example has the first four. The core blends palettes
in Oklab (S3), and the card asks the browser for the same. One from before 2023 blends in sRGB.

All 73 palettes take less than 10,000 characters. Home Assistant only sends a browser what has
changed, and `gradients` does so only when `* Colors Only` gains or loses its third colour, because
black does not count there. The history leaves the attribute out, and `unsuitable_reasons` too.
These are the sentences that somebody gets who chooses such an effect anyway.

*Added on 27 December 2026:* `light.shelf` also has `members`, the lights of the strip with their
names. [ADR 0023](0023-per-bulb-control.md#what-the-strip-tells-the-card) says what for.

An address of its own for the palettes would have been another request, and something that only this
card knows. Any card or template can read an attribute.

## How a page gets the card

Home Assistant 2026.2 and 2026.12 offer the same three ways. We have read them in its code and in
the documentation for developers:

| Way | |
|---|---|
| `add_extra_js_url()` of the frontend | **Chosen.** By its own words, it "allows custom integrations to register extra js or module". Every page then loads the file, whatever kind of dashboards there are. Nothing is left behind when FauxLed is gone. |
| To add a resource to the dashboards | There is no function for it, only the inside of another integration. It would write into a list that belongs to the user, and could not if that list is in YAML. The entry would stay after FauxLed is gone. |
| To let the user add the resource | That is the documented way, but one more step to forget. It is still possible, and [Google Cast](#left-open) needs it. |

- **The address** is `/api/fauxled/fauxled-card.js?v=0.4.0-1a2b3c4d`: the version, and a checksum of
  the file. Home Assistant lets browsers keep such a file for a month, so another file needs another
  address, even in a checkout where the version stays the same.
- **It begins with `/api/`** because the frontend keeps copies of its own of most other addresses.
- **It needs no login**, since a browser asks for a module without one. There is nothing private in
  the file.
- **A page that is already open** does not have the card yet, neither after the first strip was
  added nor after an update. It has to be reloaded.

### Home Assistant before 2026.11

FauxLed supports 2026.2.3 and later. The card was made with 2026.12, and at first it did not work
there. Three things in the frontend are different since 2026.11:

| Up to 2026.10, the frontend | So |
|---|---|
| puts a list of elements of its own in the place of the browser's, and loads the card at the same time as the script that does this. Mostly, the card came first, and then only the old list had it. The dashboard said that there is no such card. | The card adds itself once more as soon as `home-assistant` is there, the first element of the frontend. That name is the only thing that it knows of the frontend's inside. If it ever changes, newer versions lose nothing by it. |
| keeps for ever what is below a directory called `static`, and does not look at the version in the address. After an update of FauxLed, browsers would have gone on with the old card. | The address has no such directory. |
| shows the page that it has kept, and gets the new one for the next time. | Nothing. After an update, one has to reload the page twice there. |

## How it behaves

- **A gesture on the brightness is one call**, when the finger lifts. While a finger moves on the
  wheel or on the temperature, there are two calls a second at most, and the last one in any case.
- **A control stays where the user has put it** until Home Assistant has answered. Then it follows
  the light again. If the call fails, it goes back, and Home Assistant says why.
- **A touch only counts once it has moved or ended**, because it may become a scroll of the page.
- **Everything works with the keyboard** and has a role, a name and a value for a screen reader. The
  popup is the browser's own `<dialog>`, which keeps the focus inside, closes with Escape and gives
  the focus back.
- **Names go in as text and never as HTML**, because anybody may have chosen them.

## How it is tested

`node --test tests/js/*.test.mjs` needs Node 20 or later and no packages. The card has its logic in
plain functions, which `helpers.test.mjs` calls. `card.test.mjs` uses the whole card like a person:
it looks for a button by its name, drags a finger over a slider and reads what the page says.

- **The page is made up** in `dom.mjs`, in less than 300 lines: a tree of elements, and events that
  go up in it, as far as a browser would let them. A package that imitates a browser would have been
  the first dependency of the project that does not come through uv.
- **It has no sizes**, so `css.mjs` works out what the lengths in the stylesheet come to in a theme.
  That is there since [a theme took all margins off the tile](0022-a-card-like-home-assistants-own.md#themes-and-a-border-of-0).
- **The states are real.** A test of the integration compares `strip.json` with what a strip
  reports. If an attribute changes, that test fails before the card does.
- **What a made-up page cannot show was tried by hand**, in the frontends of 2026.12.3 and 2026.2.3
  with simulated lights: with a mouse, the keyboard and a finger in Chromium, and with a mouse and
  the keyboard in Firefox. That is how we found
  [what older versions do](#home-assistant-before-202611), a status that a narrow tile cut off, and
  a list that opened out of view.

## Left open

- **Safari**, and with it the app on an iPhone or iPad. Its engine did not run on the computer where
  the card was made.
- **Real lights.** The card has only been used with simulated ones. They get the same actions as
  from anywhere else.
- **Google Cast** shows dashboards on a page of its own, which only loads the resources that the
  user has added. We have read that, and not tried it.
- **The Back button of Android** does not close the popup.
- **Other languages.** The card's own words are English, like all of FauxLed's. States come in the
  language of the user.
