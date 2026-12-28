"""Aurora 2 (native): livelier northern lights, in the colours of the palette Aurora 2.

The sky is that of Aurora, but its swells come by about one and a half times as often.

Source: FauxLed's own
"""

from fauxled.native import ONE_WAY, Course, Look, native
from fauxled.natives.aurora import CONTROLS, Sky, Swell, drifting

LIVELY = Sky(Swell(7, 1, 0), Swell(11, -1.6, 1), 6)


@native(
    "Aurora 2 (native)",
    controls=CONTROLS,
    default_palette="Aurora 2",
    directions=ONE_WAY,
    closed=False,
)
def aurora_2(course: Course, lamp: int, tick: int) -> Look:
    """Drift through greens, pinks and violets."""
    return drifting(course, LIVELY, lamp, tick)
