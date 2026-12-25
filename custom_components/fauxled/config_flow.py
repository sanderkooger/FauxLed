"""Setting up a strip and changing it: which lights, in which order, and their calibration."""

from collections.abc import Callable, Sequence
from typing import Any, NamedTuple

import voluptuous as vol
from homeassistant.components.light import ATTR_SUPPORTED_COLOR_MODES
from homeassistant.components.light.const import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ENTITY_ID, CONF_NAME, PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import get_capability
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .adapters import Calibration, Capabilities
from .const import (
    CONF_BRIGHTNESS,
    CONF_CALIBRATION,
    CONF_FIXTURES,
    CONF_TRANSITION,
    DOMAIN,
)

# The list can be dragged into the order in which the lights hang.
_LIGHTS = {
    vol.Required(CONF_FIXTURES): EntitySelector(
        EntitySelectorConfig(domain=LIGHT_DOMAIN, multiple=True, reorder=True)
    )
}
_NEW_STRIP = vol.Schema({vol.Required(CONF_NAME): TextSelector(), **_LIGHTS})
_CALIBRATION = vol.Schema(
    {
        vol.Required(CONF_BRIGHTNESS): vol.All(
            NumberSelector(
                NumberSelectorConfig(
                    min=1, max=100, unit_of_measurement=PERCENTAGE, mode=NumberSelectorMode.SLIDER
                )
            ),
            vol.Coerce(int),
        ),
        vol.Required(CONF_TRANSITION): BooleanSelector(),
    }
)


class FauxLedConfigFlow(ConfigFlow, domain=DOMAIN):
    """Makes a strip from a name and a list of lights."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the name and the lights."""
        problem: _Problem | None = None
        if user_input is not None:
            fixtures: list[str] = user_input[CONF_FIXTURES]
            problem = _problem(self.hass, fixtures)
            if problem is None:
                self._async_abort_entries_match({CONF_FIXTURES: fixtures})
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={},
                    options={CONF_FIXTURES: fixtures, CONF_CALIBRATION: {}},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(_NEW_STRIP, user_input),
            **_explained(problem),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the flow that changes a strip."""
        return FauxLedOptionsFlow()


class FauxLedOptionsFlow(OptionsFlowWithReload):
    """Changes the lights of a strip, their order and their calibration."""

    _light: str  # the one that is being calibrated

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask what to change."""
        return self.async_show_menu(step_id="init", menu_options=["lights", "calibrate"])

    async def async_step_lights(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add, remove and reorder lights."""
        problem: _Problem | None = None
        if user_input is not None:
            fixtures: list[str] = user_input[CONF_FIXTURES]
            problem = _problem(self.hass, fixtures)
            if problem is None:
                kept = {light: c for light, c in self._calibration.items() if light in fixtures}
                return self._save(fixtures, kept)
        return self.async_show_form(
            step_id="lights",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(_LIGHTS), user_input or self.config_entry.options
            ),
            **_explained(problem),
        )

    async def async_step_calibrate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask which light to calibrate."""
        if user_input is not None:
            self._light = user_input[CONF_ENTITY_ID]
            return await self.async_step_calibrate_light()
        lights = EntitySelectorConfig(include_entities=self.config_entry.options[CONF_FIXTURES])
        return self.async_show_form(
            step_id="calibrate",
            data_schema=vol.Schema({vol.Required(CONF_ENTITY_ID): EntitySelector(lights)}),
        )

    async def async_step_calibrate_light(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Correct one light."""
        current = Calibration(**self._calibration.get(self._light, {}))
        if user_input is not None:
            calibration = {**self._calibration, self._light: user_input}
            return self._save(self.config_entry.options[CONF_FIXTURES], calibration)
        values = {CONF_BRIGHTNESS: current.brightness, CONF_TRANSITION: current.transition}
        return self.async_show_form(
            step_id="calibrate_light",
            data_schema=self.add_suggested_values_to_schema(_CALIBRATION, values),
            description_placeholders={"light": _name(self.hass, self._light)},
        )

    @property
    def _calibration(self) -> dict[str, dict[str, Any]]:
        calibration: dict[str, dict[str, Any]] = self.config_entry.options.get(CONF_CALIBRATION, {})
        return calibration

    def _save(self, fixtures: list[str], calibration: dict[str, Any]) -> ConfigFlowResult:
        changes = {CONF_FIXTURES: fixtures, CONF_CALIBRATION: calibration}
        return self.async_create_entry(data={**self.config_entry.options, **changes})


class _Problem(NamedTuple):
    """A reason to refuse a list of lights."""

    error: str  # the key of the text
    lights: str = ""  # the names of the lights it is about


def _problem(hass: HomeAssistant, fixtures: Sequence[str]) -> _Problem | None:
    """Return what is wrong with a list of lights, if anything."""
    if not fixtures:
        return _Problem("no_lights")
    checks: dict[str, Callable[[str], bool]] = {
        "duplicate": lambda light: fixtures.count(light) > 1,
        "not_found": lambda light: _modes(hass, light) is None,
        "only_switches": lambda light: _only_switches(hass, light),
        "is_a_strip": lambda light: _is_a_strip(hass, light),
    }
    for error, applies in checks.items():
        if lights := [_name(hass, light) for light in dict.fromkeys(fixtures) if applies(light)]:
            return _Problem(error, ", ".join(lights))
    return None


def _explained(problem: _Problem | None) -> dict[str, Any]:
    """Return the arguments of a form that show a problem next to the list of lights."""
    if problem is None:
        return {}
    return {
        "errors": {CONF_FIXTURES: problem.error},
        "description_placeholders": {"lights": problem.lights},
    }


def _modes(hass: HomeAssistant, light: str) -> list[str] | None:
    """Return the colour modes of a light, or None if Home Assistant does not know the light."""
    try:
        return get_capability(hass, light, ATTR_SUPPORTED_COLOR_MODES) or []
    except HomeAssistantError:
        return None


def _only_switches(hass: HomeAssistant, light: str) -> bool:
    # A light that has not said what it can do gets the benefit of the doubt.
    modes = _modes(hass, light)
    return bool(modes) and Capabilities.probe({ATTR_SUPPORTED_COLOR_MODES: modes}).mode is None


def _is_a_strip(hass: HomeAssistant, light: str) -> bool:
    entry = er.async_get(hass).async_get(light)
    return entry is not None and entry.platform == DOMAIN


def _name(hass: HomeAssistant, light: str) -> str:
    state = hass.states.get(light)
    return light if state is None else state.name
