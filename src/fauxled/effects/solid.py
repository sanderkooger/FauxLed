"""Solid: the whole strip in the first colour.

Source: WLED's effect list, https://kno.wled.ge/features/effects/
"""

from fauxled.color import RGB
from fauxled.effect import SOLID, EffectSpec, Settings


def solid(settings: Settings, length: int) -> tuple[RGB, ...]:
    """Return the first colour for every light."""
    return (settings.colors[0],) * length


SPEC = EffectSpec(code=SOLID, name="Solid", controls={"color1": "Fx"}, draw=solid)
