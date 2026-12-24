"""Home Assistant's test helpers, from whichever package is installed.

Python 3.14 gets Home Assistant's own package; Python 3.13 its predecessor, which has the last Home
Assistant for that version of Python. See docs/adr/0002-shipping-the-core.md.
"""

try:
    from pytest_homeassistant.common import (
        MockConfigEntry,
        async_capture_events,
        async_fire_time_changed,
        mock_restore_cache_with_extra_data,
    )
    from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
except ImportError:
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_capture_events,
        async_fire_time_changed,
        mock_restore_cache_with_extra_data,
    )
    from pytest_homeassistant_custom_component.components.diagnostics import (
        get_diagnostics_for_config_entry,
    )

__all__ = [
    "MockConfigEntry",
    "async_capture_events",
    "async_fire_time_changed",
    "get_diagnostics_for_config_entry",
    "mock_restore_cache_with_extra_data",
]
