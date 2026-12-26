"""The native effects, one module each. Importing this package registers them all."""

from collections.abc import Mapping
from importlib import import_module
from pkgutil import iter_modules
from types import MappingProxyType

from fauxled.native import NativeSpec, registered

for _module in iter_modules(__path__):
    import_module(f"{__name__}.{_module.name}")

NATIVES: Mapping[str, NativeSpec] = MappingProxyType(registered())
