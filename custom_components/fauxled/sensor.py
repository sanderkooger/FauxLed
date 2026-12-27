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
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfFrequency, UnitOfTime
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
    more: Callable[[Runtime], dict[str, Any] | None] = lambda _: None  # its attributes
    available: Callable[[Runtime], bool] = lambda _: True
    follows: bool = False  # a change of the strip can give it another meaning at once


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


def _latencies(runtime: Runtime) -> dict[str, Any]:
    """Return the latency of each light. The mode says whether that is until it answers."""
    return {
        "delivery_mode": runtime.delivery_mode_now,
        "lights": {f.entity_id: milliseconds(f.latency) for f in runtime.fixtures},
    }


def _fades_on_time(runtime: Runtime) -> int | None:
    part = runtime.fades_on_time
    return None if part is None else round(100 * part)


def _pace(runtime: Runtime) -> dict[str, Any] | None:
    """Return what a native effect asks of the lights and the network, and what they have missed."""
    if runtime.plan is None:
        return None
    course, measured = runtime.plan.course, runtime.commands_per_second
    still = course.spec.still
    return {
        "seconds_per_spot": None if still else round(course.seconds_per_spot, 2),
        "spots_per_fade": None if still else course.spots,
        "palette_knots": len(course.knots) or None,
        "commands_per_second": round(course.load, 2),
        "commands_per_second_measured": None if measured is None else round(measured, 2),
        "knots_skipped": sum(fixture.knots_skipped for fixture in runtime.fixtures),
    }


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
        available=lambda runtime: not runtime.fading,
        follows=True,
    ),
    FauxLedSensorDescription(
        key="fades_on_time",
        translation_key="fades_on_time",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=_fades_on_time,
        more=_pace,
        available=lambda runtime: runtime.fading,
        follows=True,
    ),
    FauxLedSensorDescription(
        key="max_latency",
        translation_key="max_latency",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        value=_max_latency,
        more=_latencies,
        follows=True,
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
        """Have some sensors say at once if something else is measured now, or nothing at all."""
        await super().async_added_to_hass()
        if self.entity_description.follows:
            self.async_on_remove(self._runtime.async_listen(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        """Return whether what is on has such a number."""
        return self.entity_description.available(self._runtime)

    @property
    def native_value(self) -> float | None:
        """Return the number as it is now."""
        return self.entity_description.value(self._runtime)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return what explains the number."""
        return self.entity_description.more(self._runtime)
