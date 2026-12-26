"""All effects that a strip can show, in the order in which people see them.

There are two families. The effects of WLED are frames, which ``fauxled.effect`` draws. The native
ones are fades, which ``fauxled.native`` describes and ``fauxled.planner`` gives to the lamps.
"""

from collections.abc import Mapping
from types import MappingProxyType

from fauxled.effect import SOLID, EffectSpec, listed
from fauxled.effects import EFFECTS
from fauxled.native import NativeSpec
from fauxled.natives import NATIVES

type Spec = EffectSpec | NativeSpec

# Solid is plain light, which both families would show in the same way. It stays the first.
_SPECS: tuple[Spec, ...] = (
    EFFECTS[SOLID],
    *NATIVES.values(),
    *(EFFECTS[entry.code] for entry in listed(spec.meta for spec in EFFECTS.values())[1:]),
)
CATALOGUE: Mapping[str, Spec] = MappingProxyType({spec.code: spec for spec in _SPECS})


def find(code: object) -> Spec:
    """Return the effect with a code; raises ``ValueError`` if there is none."""
    if not isinstance(code, str) or code not in CATALOGUE:
        raise ValueError(f"effect {code} is not implemented")
    return CATALOGUE[code]
