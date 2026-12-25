"""Wavesins: every light swells once a second, and its colour swings within a part of the palette.

- "Brightness variation" is how far neighbours are out of step: not at all at 0, by half a turn at
  128, so that they swell alternately, and by a whole one at 255.
- "Starting color" and "Range of colors" choose the part of the palette: where it begins, and how
  much it has, up to all of it.
- "Color variation" is how far the colours of neighbours are out of step, from not at all to an
  eighth of a turn.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, its description in the list of
WLED-Utils, https://github.com/scottrbailey/WLED-Utils, and the timing of the preview
"""

from math import cos, tau

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect

WAVE_MS = 1010
SWING_MS = 8000
DIM = 0.1  # how light it is between two waves


def _swell(turns: float) -> float:
    return 0.5 - 0.5 * cos(tau * turns)


@effect("FX_MODE_WAVESINS")
def wavesins(ctx: Context) -> RGB:
    """Dim a colour of the chosen part."""
    swing = _swell(ctx.t / SWING_MS + ctx.x * ctx.custom3 / 256)
    color = ctx.palette((ctx.custom1 + ctx.custom2 * swing) / 256, moving=True)
    level = _swell(ctx.t / WAVE_MS + ctx.x * ctx.intensity / 256)
    return mix(BLACK, color, DIM + (1 - DIM) * level)
