"""Diagnostic sensors: how well the lights of a strip keep up (H6, T3)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfFrequency, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import StripEntity
from .runtime import FauxLedConfigEntry, Runtime
from .self_test import milliseconds

PARALLEL_UPDATES = 0  # the numbers are already there
SCAN_INTERVAL = timedelta(seconds=30)  # they change with every frame, which nobody can follow


@dataclass(frozen=True, kw_only=True)
class FauxLedSensorDescription(SensorEntityDescription):
    """A sensor, and where it gets its value from."""

    value: Callable[[Runtime], float | None]


def _count(name: str) -> FauxLedSensorDescription:
    return FauxLedSensorDescription(
        key=f"frames_{name}",
        translation_key=f"frames_{name}",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value=lambda runtime: sum(getattr(fixture, name) for fixture in runtime.fixtures),
    )


def _max_latency(runtime: Runtime) -> int | None:
    latencies = [latency for fixture in runtime.fixtures for latency in fixture.latencies]
    return milliseconds(max(latencies, default=None))


SENSORS = (
    _count("sent"),
    _count("skipped"),
    _count("dropped"),
    FauxLedSensorDescription(
        key="tick_rate",
        translation_key="tick_rate",
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda runtime: round(runtime.tick_rate, 2),
    ),
    FauxLedSensorDescription(
        key="max_latency",
        translation_key="max_latency",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        value=_max_latency,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FauxLedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors of a strip."""
    async_add_entities(StripSensor(entry, description) for description in SENSORS)


class StripSensor(StripEntity, SensorEntity):
    """One number about the frames of a strip."""

    entity_description: FauxLedSensorDescription
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"lights"})

    def __init__(self, entry: FauxLedConfigEntry, description: FauxLedSensorDescription) -> None:
        """Describe the sensor."""
        super().__init__(entry, description.key)
        self.entity_description = description

    async def async_added_to_hass(self) -> None:
        """Have the latency say at once if something else is measured now."""
        await super().async_added_to_hass()
        if self.entity_description.key == "max_latency":
            self.async_on_remove(self._runtime.async_listen(self.async_write_ha_state))

    @property
    def native_value(self) -> float | None:
        """Return the number as it is now."""
        return self.entity_description.value(self._runtime)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the latency of each light, for the sensor that shows the highest.

        The mode says what that is: how long a light takes to answer, or a call to return.
        """
        if self.entity_description.key != "max_latency":
            return None
        return {
            "delivery_mode": self._runtime.delivery_mode,
            "lights": {f.entity_id: milliseconds(f.latency) for f in self._runtime.fixtures},
        }
