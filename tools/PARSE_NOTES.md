# Parse notes

How [`build_manifest.py`](build_manifest.py) derives each manifest field from the reference,
`wled/WLED` at commit `8122976c6c2acfe03bd150af198edee12ea3be12`, and how each rule was checked.
The entries named under "checked on" were read by hand and are asserted in
[`tests/test_manifest.py`](../tests/test_manifest.py).

## Effect count: 219, not 220

Three quick ways to count effects in the reference all give 220, each for a different reason:

| Counted | Result | The one that is not an effect |
|---|---|---|
| lines with a registration call | 220 | one is commented out: `FX_MODE_METEOR_SMOOTH`, merged into Meteor |
| lines with a metadata string | 220 | one is commented out: an old copy of the PS Attractor string |
| effect IDs defined in `FX.h` | 220 | `FX_MODE_BINMAP` is defined but never registered |
| **live registrations** | **219** | each has exactly one live metadata string |

A firmware build can contain fewer. With both particle systems on and GIF support off, 211 remain:
Image needs GIF support, and the particle system replaces Fire 2012, Fireworks 1D, Rolling Balls,
Fireworks Starburst, Dancing Shadows, Ghost Rider and Blobs. The manifest lists all 219.

## Effect fields

A metadata string reads `Name@controls;colours;palette;flags;defaults`. Fields can be missing from
the right. In the manifest, `null` means a field is missing; `""` or `[]` means it is there but
empty.

| Field | Rule | Checked on |
|---|---|---|
| `index` | position in registry order, from 0 | Solid, Copy Segment, Blink, PS Springy |
| `code` | the `FX_MODE_*` code in the registration | all 219, by compiler (see below) |
| `name` | text before `@`, or the whole string if there is none | Solid, Copy Segment, Blink |
| `metadata_raw` | the whole string, verbatim | all 219, by compiler |
| `params_raw` | first field, split on commas | Blink, Chase, Dissolve |
| `colors_raw` | second field, split on commas | Running Dual, Two Dots, Akemi |
| `palette_raw` | third field | Blink, Akemi, Matrix |
| `flags_raw` | fourth field | Blink, Rain, Matrix, Pixels |
| `defaults_raw` | fifth field | Rain, Juggle, Candle |

- `index` is **not** WLED's numeric effect ID. Copy Segment has index 1 and WLED ID 77.
- The slots in `params_raw` are, in order: speed, intensity, custom 1–3, checkbox 1–3. The slots in
  `colors_raw` are colours 1–3. `!` means WLED's default label; an empty slot means the control is
  hidden. Slots are kept verbatim, including the leading space in Julia's `" Blur"`.
- Solid and Oscillate have no `@`. For Oscillate, WLED then shows its default controls: speed,
  intensity, three colours and the palette. For Solid it shows the first colour only.

## Dimension

`1` means the effect runs on a strip; `2` means it needs a matrix. WLED's flags are single
characters: `0` single light, `1` strip, `2` matrix, `v` reacts to volume, `f` reacts to frequency.

| Flags field | `dimension` | Effects | Checked on |
|---|---|---|---|
| contains `1` | 1 | 71 | Blink, Meteor, Rain |
| missing or empty (WLED's default is 1-D) | 1 | 93 | Rainbow, Scan, Twinkle |
| contains `2` but not `1` | 2 | 54 | Matrix, Game Of Life, PS Fire |
| contains anything but `0 1 2 v f` | null | 1 | see "Undetermined" |

Nine effects are flagged `12`. They run on both, so they count as 1.

Cross-check on every effect: a throwaway script tested whether each effect's code gives up when
there is no matrix, and printed only yes or no. It matched the flags for all 218 effects with
readable flags: 54 give up, 164 do not.

The flags also show 37 audio-reactive effects (`v` or `f`), 28 of them 1-D.

WLED's [list of effects](https://kno.wled.ge/features/effects/) has 213 of the 219, with signs for
strip, matrix and sound. They agree with the manifest for all but five: Flow Stripe has the sign for
a strip, PS Springy has none for sound, and the 2-D effects PS Attractor, PS Spray and PS Blobs
differ in theirs for sound.

## Category

- `particle` (31: 15 in 1-D, 16 in 2-D): the code starts with `FX_MODE_PARTICLE` or `FX_MODE_PS`
  **and** the name starts with `PS `. If only one of the two holds, the category is null; that never
  happens in this reference. Checked on PS Fire, PS Chase and PS Springy. A throwaway script also
  confirmed that these 31 effects, and no others, use WLED's particle engine.
- `copy` (1): Copy Segment, matched by its code. It is a class of one, so a three-entry check is
  not possible.
- `standard` (187): everything else, including the audio-reactive effects.

## Reading controls and defaults

The manifest keeps the fields as they are. `controls()` and `defaults()` in
[`effect.py`](../src/fauxled/effect.py) read them, by the rules on WLED's
[JSON API page](https://kno.wled.ge/interfaces/json-api/#effect-metadata).

| Rule | Checked on |
|---|---|
| `sx ix c1 c2 c3 o1 o2 o3 pal` preset the speed, intensity, custom 1–3, checkboxes 1–3 and palette ID | Color Clouds, Fireworks, PacMan |
| `m12 si rev mi rY mY` preset nothing that a strip has, and are ignored | Pixels, Twinkle, Scrolling Text |
| `!` stands for WLED's own label: "Effect speed", "Custom 1", "Fx", "Color palette" and so on | Blink, Rainbow, Color Clouds |
| an empty field hides its controls; a missing one shows the usual ones | Pride 2015, Solid Pattern Tri, Oscillate |

- What an effect does not preset keeps its value. WLED's web interface starts with speed and
  intensity at 128. Examples on the JSON API page have custom 1–3 at 128, 128 and 16, and the
  colours orange, black and black.
- Flow Stripe has its default in the wrong field (see "Undetermined"), so `defaults()` misses it.

## Palettes

- **Names** come from WLED's palette name list: 73 names, in slot order. `index` is WLED's palette
  ID.
- **Kind.** The reference has colour tables for the last 67 names, which are `gradient`. The six
  names before them are computed at run time and are `meta`.
- **Pairing.** Names and colour tables are paired by slot, because that is how WLED looks them up.
  The reference names two slots the other way round from its colour tables: slot 22 is called
  "Beach" but holds the table labelled Beech, and slot 26 the reverse. The manifest reproduces what
  a WLED user sees. Do not "fix" it.
- **Gradients (60).** Rows of position, red, green, blue. A table is accepted only if every row is
  complete, every number is 0–255, and positions run from 0 up to 255. Two stops at the same
  position are a hard colour edge and are kept (Beach and Sunset 2 have them). Checked on Sunset,
  Tiamat, Yelblu Hot, Fireworks, Beach and Beech.
- **Sixteen-colour palettes (7: Party to Rainbow Bands).** The reference lists sixteen colours and
  no positions, so `position` is null. Named colours are looked up in the reference's own colour
  table. Checked on Party, Cloud and Rainbow Bands.
- **Colour values are as stored.** WLED's source says its palettes are tuned to look right after
  WLED applies its default output gamma of 2.2. The manifest does not convert anything, and neither
  does the engine ([ADR 0001](../docs/adr/0001-engine-design-and-language.md#palettes) says why).
- Some effects, such as Pacifica, have private colour tables in their code. Those are not palette
  slots and are not in the manifest.

## Compiler check

To check the parser itself, the registry and the palette tables were compiled with gcc outside this
repository and compared with the manifests. All 219 effects (code and metadata, in order) and all
565 stops of the 67 colour palettes were identical.

## Undetermined

1. **`dimension` of Flow Stripe is null.** WLED's metadata has `pal=11`, a default, where the flags
   belong. No other effect does this, so no rule for it can be checked on three entries. The
   evidence points to 1-D: it is registered among the 1-D effects, its code does not need a matrix,
   and WLED's interface and its documentation mark it 1-D. WLED reads defaults from the last field,
   so palette 11 does work as its default there.
2. **The seven sixteen-colour palettes have no positions**, because the reference gives none.
