# Parse notes

How [`build_manifest.py`](build_manifest.py) derives the manifest of the palettes from the
reference, `wled/WLED` at commit `8122976c6c2acfe03bd150af198edee12ea3be12`, and how each rule was
checked. The palettes named under "checked on" were read by hand and are asserted in
[`tests/test_manifest.py`](../tests/test_manifest.py).

Until [ADR 0024](../docs/adr/0024-the-legacy-family-is-removed.md), there was a manifest of WLED's
effects too. The history of this file has the rules for it.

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

## FauxLed's own palettes

They do not come from the reference. `OWN_PALETTES` in the generator has them, and it puts them
after WLED's, each with the `note` that it is our own. So far, that is Christmas with the number 73.

A strip saves the number of its palette. So **Christmas has to keep its number**, also if a newer
reference has more than 73 palettes. The generator does not take care of that: it would give
Christmas the next free one. The test with the golden hash fails then.

## Compiler check

To check the parser itself, the palette tables were compiled with gcc outside this repository and
compared with the manifest. All 565 stops of the 67 colour palettes were identical.

## Undetermined

**The seven sixteen-colour palettes have no positions**, because the reference gives none. The core
spreads their colours evenly.
