# ADR 0007: playlists

Date: 25 December 2026 · Status: accepted · Scope: Phase 4, the core package and the integration

*Amended on 28 December 2026:* [ADR 0024](0024-the-legacy-family-is-removed.md) has removed WLED's
effects. An entry has no speed, intensity, custom sliders or checkboxes any more. The rest of this
record still holds.

## Decision

1. **A playlist is a list of looks, each with a time.** A look is an effect with its controls. The
   strip shows one after another, for a number of rounds or without end (H3).
2. **The core plays it**, not Home Assistant. `Playlist` is a plan that never changes. The strip
   keeps two numbers: which entry is on, and for how long.
3. **An entry begins at its own moment**, not at the next frame. Times are real ones, whatever the
   master speed.
4. **The user stays in charge.** Choosing an effect ends the playlist. Any other change holds until
   the next entry.
5. **`start_playlist` takes the whole list.** FauxLed keeps no playlists with names. A script in
   Home Assistant is a place for one.

Codes such as H3 refer to [requirements.md](../requirements.md).

## Why in the core

An automation with a delay after each effect can already do something like it. It is not enough:

- **Restarts.** Home Assistant forgets a script that is running. The strip saves its playlist with
  the rest of its state, and goes on where it was (S9).
- **Time.** A strip has a clock of its own, which stands still while it is off. So a playlist waits
  there too. And the same ticks give the same frames (R5), so tests can check it without waiting.
- **Fades.** The strip knows both looks, and fades from one to the other without passing white (S4).

## What an entry is

| | WLED's playlists, as its documentation describes them | FauxLed |
|---|---|---|
| An entry | the number of a preset | an effect and its controls, because FauxLed has no presets |
| Its time | in tenths of a second, 10 seconds by default | from a second to a day, 10 seconds by default |
| Transition | one for each entry, or one for all | one for all, 0.75 seconds by default |
| Rounds | a number, or 0 for no end, which is the default | the same |
| Afterwards | a last preset, or else the last entry stays | the last entry stays |
| By hand | on to the next entry | on to the next, or back |

- **An entry is a complete look.** What it does not mention is as WLED presets it with the effect,
  or as on a new strip. So it looks the same in every round, whatever was changed by hand before.
- **The same effect twice in a row goes on**, and only its controls change. A rainbow does not jump
  back to its start because its palette is another one now.
- **Brightness and master speed are not part of it.** They belong to the user (S5, P2a).
- **A second is the least.** With one change a second, a list cannot flash more than once in two
  seconds by itself. The effects in it still can.
- **At most 100 entries**, because the state of a strip is saved with all of them.

## By hand

- `next_effect` and `previous_effect` go through the entries while a playlist plays. The fade takes
  the usual 0.75 seconds then, even if the playlist has a transition of a minute: who presses a
  button wants to see something.
- Before the first entry comes the last one. After the last entry of the last round, the playlist is
  over, and the strip stays as it is.
- Choosing the effect that is on already ends a playlist too. Scenes choose an effect every time,
  and a scene must not turn into something else after a while.
- A strip that is off stays off. The playlist starts, or goes on, once it is switched on.

## In the strip

`Strip.advance` asks the playlist which entry is on after the time that has passed. If that is
another one, the old look goes on until the exact moment, the new one takes over, and gets the rest
of the time. A gap of any length costs one division, not a loop over the entries in it.

A fade between two entries is never longer than the entry that it leads to. Otherwise that one would
never be seen as it is.

A frame takes as long with a playlist of 100 entries as without one: 0.12 ms for eight fixtures. The
saved form of the list is made once, and only the two numbers change.

In Home Assistant, the attribute `playlist` has the list in the words of the service, and
`playlist_entry` the number of the entry. Both change with the entry and not with the frame.

## What v1 leaves out

Each of these would need more settings than it is worth before anybody has asked for it:

- **Playlists with names**, to choose from a list. They would need a place to be edited. A script
  has both.
- **A last look** after the last round. Another entry at the end of a list with one round does the
  same.
- **A transition for each entry.** The strip could do it; the form would get another field.
- **Shuffling, and entries by chance.** The palette `* Random Cycle` brings some chance.
- **Playlists in playlists.**
- **Starting one from a scene.** Home Assistant decides what a scene keeps of a light, and that is
  the effect. A script can start one.
