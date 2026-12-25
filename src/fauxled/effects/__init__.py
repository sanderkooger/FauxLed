"""The effects, one module each. Importing this package registers them all."""

from collections.abc import Mapping
from importlib import import_module
from pkgutil import iter_modules
from types import MappingProxyType

from fauxled.effect import EffectSpec, registered

for _module in iter_modules(__path__):
    import_module(f"{__name__}.{_module.name}")

EFFECTS: Mapping[str, EffectSpec] = MappingProxyType(registered())


def find(code: object) -> EffectSpec:
    """Return the effect with a ``FX_MODE_*`` code; raises ``ValueError`` if there is none."""
    if not isinstance(code, str) or code not in EFFECTS:
        raise ValueError(f"effect {code} is not implemented")
    return EFFECTS[code]
