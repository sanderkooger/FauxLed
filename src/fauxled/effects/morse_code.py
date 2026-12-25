"""Morse Code: WLED's message "I Love WLED!" runs through the strip in dots and dashes.

A dash is as long as three dots. After each of them comes a gap as long as a dot, after a letter one
of three dots, and after a word one of seven.

- "Color": how fast the colour changes from sign to sign. At 0, each word has a colour of its own.
- "Flash": the whole strip flashes the message instead.
- "Punctuation": the exclamation mark is a part of it.
- "EndOfMessage": at the end comes the sign that says so.

WLED shows the name of the segment, and this message if it has none. A strip here has no place for a
text, so it is always this one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and what its authors wrote about
the effect in WLED's pull requests 5252 and 5898
"""

from fauxled.color import BLACK, RGB, cover
from fauxled.effect import Context, effect

UNIT_MS = 400  # the length of a dot
SIGNS = {"D": "-..", "E": ".", "I": "..", "L": ".-..", "O": "---", "V": "...-", "W": ".--"}
MARK = "-.-.--"
END = ".-.-."
GAP = -1


def spelled(*, mark: bool, end: bool) -> list[int]:
    """Return which word is on in each unit of the message, or ``GAP`` between the signs."""
    words = [[SIGNS[letter] for letter in word] for word in ("I", "LOVE", "WLED")]
    words[-1] += [MARK] * mark
    words += [[END]] * end
    units: list[int] = []
    for number, word in enumerate(words):
        for sign in word:
            for part in sign:
                units += [number] * (3 if part == "-" else 1) + [GAP]
            units += [GAP] * 2
        units += [GAP] * 4
    return units


MESSAGES = {
    (mark, end): spelled(mark=mark, end=end) for mark in (False, True) for end in (False, True)
}


@effect("FX_MODE_MORSECODE", default_palette="Rainbow")
def morse_code(ctx: Context) -> RGB:
    """Show the unit that has come to the pixel, and the next one as far as it covers it."""
    unit, progress = divmod(ctx.t / UNIT_MS, 1)
    if ctx.check1:
        return _unit(ctx, int(unit))
    place = ctx.x + int(unit)
    return cover(_unit(ctx, place), _unit(ctx, place + 1), progress)


def _unit(ctx: Context, place: int) -> RGB:
    message = MESSAGES[ctx.check2, ctx.check3]
    word = message[place % len(message)]
    if word == GAP:
        return BLACK
    return ctx.palette(place * ctx.custom3 / 256 if ctx.custom3 else word / 4, moving=True)
