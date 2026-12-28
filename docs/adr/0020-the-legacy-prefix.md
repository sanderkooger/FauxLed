# ADR 0020: the prefix L-, and names that stay valid

Date: 27 December 2026 · Status: accepted · Scope: the names of effects in the core, in the
integration, in `fauxled` and in the tools, and `parity.json`

*Amended on 28 December 2026:* **This is superseded by
[ADR 0024](0024-the-legacy-family-is-removed.md).** WLED's effects are removed. No effect has the
prefix any more, and a name from before it finds nothing. The two auroras keep " (native)" in their
names. Runner is called Runner Wave now, and as the third decision says, its old name
[stays valid for ever](0024-the-legacy-family-is-removed.md#effects-with-another-name).

## Decision

1. **WLED's effects are shown as `L-` and WLED's name**, such as L-Rainbow and L-Aurora. Solid keeps
   its name, because it is plain light.
2. **The list has Solid, then the native effects, and then WLED's.** Each family is in the order of
   its names, as before.
3. **The names from before the prefix stay valid for ever**, wherever somebody names an effect. They
   lead to the same effect as before, and no list has them.
4. **What FauxLed says has the name that is shown. What a strip saves has the code**, which never
   changes.
5. **No native effect has a name that leads to one of WLED's.** So the auroras stay
   "Aurora (native)" and "Aurora 2 (native)" for good.
6. **The prefix is written down in one place**, `PREFIX` in `effect.py`.

## Why a prefix

Which lights an effect suits depends on its family ([ADR 0013](0013-fades-next-to-frames.md)). A
bulb that answers twice a second shows every fade of Runner, but only a fifth of the frames of
Rainbow. Both were names in the same list, and nothing said so.

The name is what goes everywhere: into the dialog of the light, into automations and scenes, to
voice assistants and into the report of a self-test. Home Assistant's list of effects has room for
nothing else. The prefix is in front because some sort that list, as a light group does. A family
stays together there too.

**`L-` stands for "legacy", and that means the way to the lights**: a command for every frame, which
takes fast lights. It does not mean the effects, or that they are to go. They have WLED's names,
controls and defaults, and FauxLed computes every frame of them exactly. Neither their code nor the
hashes of their golden frames have changed. What a slow bulb shows of them is not exact, and the
prefix is there to say that.

## Three names

| | Example | Who has it | When it changes |
|---|---|---|---|
| The code | `FX_MODE_AURORA`, `FAUXLED_AURORA` | what a strip saves, the manifests, the golden frames and traces | never |
| WLED's name, `spec.meta.name` | Aurora | the manifests and all that is about parity (P1), byte for byte | if WLED changes it |
| The name that is shown, `spec.name` | L-Aurora | everything that people see | with the one before |

`parity.json` has all three for every effect, and its family: `solid`, `native` or `wled`.

## Where a name becomes an effect

`catalogue.py` makes two tables when it is loaded, from the effects that are registered. `ALIASES`
has WLED's name of each effect that is shown under another one. `NAMES` has these and all names that
are shown, in small letters. Two functions look things up there:

| Where an effect is named | Who looks it up |
|---|---|
| `light.turn_on`, also from a scene, a light group or a voice assistant | `named()` |
| `fauxled.set_effect`, `fauxled.start_playlist` and `fauxled.self_test` | `named()` |
| `fauxled preview --effect` and `tools/bench_lights.py --effects` | `named()` |
| What a strip has saved: its effect, and the entries of its playlist | `find()` |

`named()` is for what people write: a name or an alias, in any case. `find()` is for what was saved.
That is a code, but a name or an alias will do.

- **Nothing that was saved has to be converted.** Every version has saved codes, also in playlists,
  and the options of a strip name no effect. `find()` knows the names for states that somebody has
  written by hand.
- **A name turns into the code at once**, so nothing behind these two functions ever meets an alias.
  A playlist that is started with "Rainbow" says L-Rainbow and saves `FX_MODE_RAINBOW_CYCLE`.
- **An effect that comes later has both names from the start.** Who knows WLED will try WLED's name.

**For ever** also means: if WLED changes a name. The tables follow the manifest, so a new name would
push out the old one. That is why `tests/old_names.py` has the 135 names that people saw before the
prefix. The tests try each of them in every place of the table above, and fail until it works again.

## What an alias cannot do

An alias helps whoever sets an effect. **Whoever reads it gets the new name.** A template, a
condition or a trigger that compares the attribute `effect` with "Aurora" is silently false from now
on. That breaks something, so the changelog has it under a heading of its own, and
[the guide](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/guide.md#old-names-of-effects)
says how to find such places.

| To avoid that | Why not |
|---|---|
| Go on reporting the old name | The strip would show an effect that is not in its own list. |
| Another attribute with the old name | An automation would have to be changed to use it, and can just as well be given the new name. |
| A warning in the log | FauxLed does not see who reads an attribute. |

## The names of native effects

"Aurora" is in automations that mean WLED's effect. If a native one took that name, they would
silently show something else. [ADR 0018](0018-the-native-catalogue.md#names) first wanted to give
the native auroras the plain names as soon as WLED's had a prefix. The aliases rule that out.

`@native` refuses a name that any of WLED's 219 effects has, in any case, and one that begins with
`L-`. A test compares the names of all native effects with WLED's and with every alias.

## Left open

- **Google Assistant** takes the names from the list of the strip, so it does not know the old ones.
  We have read that in the code of Home Assistant, and not tried it.
