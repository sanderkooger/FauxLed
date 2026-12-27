"""Aurora 2 (native): livelier northern lights, in the colours of the palette Aurora 2.

The sky is that of Aurora, but its swells come by about one and a half times as often.

Source: FauxLed's own
"""

from fauxled.native import ONE_WAY, Course, Edge, native
from fauxled.natives.aurora import CONTROLS, KNOTS, Drift, Sky, drifting

LIVELY: Sky = (Drift(7, 1, 0), Drift(11, -1.6, 1), Drift(5, 2.6, 2))


@native(
    "Aurora 2 (native)",
    controls=CONTROLS,
    channels=("color", "brightness"),
    default_palette="Aurora 2",
    directions=ONE_WAY,
    knots=KNOTS,
    fades=KNOTS,
    along=False,
    closed=False,
    grain=1 / 8,
)
def aurora_2(course: Course, lamp: int, phase: float) -> Edge:
    """Drift through greens, pinks and violets."""
    return drifting(course, LIVELY, lamp, phase)
