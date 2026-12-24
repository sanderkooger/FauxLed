"""Makes the FauxLed core importable under its own name, ``fauxled``.

A release has the core in the directory ``core`` next to this file. A checkout has no such
directory, and uses the installed package. See docs/adr/0002-shipping-the-core.md.
"""

import importlib.util
import sys
from pathlib import Path

_BUNDLED = Path(__file__).parent / "core" / "__init__.py"

if _BUNDLED.exists() and "fauxled" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "fauxled", _BUNDLED, submodule_search_locations=[str(_BUNDLED.parent)]
    )
    assert _spec is not None
    assert _spec.loader is not None
    _core = importlib.util.module_from_spec(_spec)
    sys.modules["fauxled"] = _core
    _spec.loader.exec_module(_core)

if importlib.util.find_spec("fauxled") is None:
    raise ImportError(
        "The FauxLed core is missing. Install FauxLed from fauxled.zip, which is part of every "
        "release; the source code alone does not contain it."
    )
