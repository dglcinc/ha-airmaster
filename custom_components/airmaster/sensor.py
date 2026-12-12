# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""Temperatures, airflow, blower speed, the air handler's type, WiFi signal and the stored airflows of one unit."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import (
    REVOLUTIONS_PER_MINUTE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTemperature,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AirMasterConfigEntry, AirMasterCoordinator
from .entity import AirMasterEntity


# The translation key every extra probe carries. The card finds a unit's entities by translation key, never by entity id.
EXTRA = "extra"


def _temperature(key: str, translation_key: str | None = None) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        translation_key=translation_key or key,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
    )


def _stored(key: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_FEET_PER_MINUTE,
        entity_category=EntityCategory.DIAGNOSTIC,
    )


# The same keys, names, classes and units as the firmware's MQTT discovery (MqttDiscovery.h). The stored airflows are
# numbers there, and only when the owner allows changes; here they are read-only sensors.
SENSORS: tuple[SensorEntityDescription, ...] = (
    _temperature("wsup"),
    _temperature("wret"),
    _temperature("asup"),
    _temperature("aret"),
    SensorEntityDescription(
        key="cfm",
        translation_key="cfm",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_FEET_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="rpm",
        translation_key="rpm",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="rssi",
        translation_key="rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    _stored("cfm_g"),
    _stored("cfm_y1"),
    _stored("cfm_y2"),
    _stored("cfm_w1"),
    _stored("cfm_w2"),
    _stored("cfm_e"),
)

# The air handler's type, which the control board reports as a number: 1218, 2430, 3036, 3642 or 4860.
MODEL = SensorEntityDescription(key="model", translation_key="model", entity_category=EntityCategory.DIAGNOSTIC)


async def async_setup_entry(hass: HomeAssistant, entry: AirMasterConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the sensors of one unit, and each extra probe as the owner names it."""
    coordinator = entry.runtime_data
    async_add_entities(AirMasterSensor(coordinator, description) for description in SENSORS)
    async_add_entities([AirMasterModel(coordinator, MODEL)])

    # An extra probe the owner has since unnamed leaves the registry.
    registry = er.async_get(hass)
    prefix = f"{coordinator.serial}_t_"
    wanted = {f"{coordinator.serial}_{key}" for key in coordinator.extra_keys}
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id.startswith(prefix) and entity.unique_id not in wanted:
            registry.async_remove(entity.entity_id)

    known: set[str] = set()

    @callback
    def add_extras() -> None:
        new = coordinator.extra_keys - known
        if new:
            known.update(new)
            async_add_entities(AirMasterSensor(coordinator, _temperature(key, EXTRA), probe=key[2:]) for key in sorted(new))

    add_extras()
    entry.async_on_unload(coordinator.async_add_listener(add_extras))


class AirMasterSensor(AirMasterEntity, SensorEntity):
    """One numeric reading."""

    def __init__(self, coordinator: AirMasterCoordinator, description: SensorEntityDescription, probe: str | None = None) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        if probe:
            self._attr_translation_placeholders = {"probe": probe}

    @property
    def native_value(self) -> float | int | None:
        return self._value


class AirMasterModel(AirMasterSensor):
    """The air handler's type, worded as the unit's own page words it: Unico 2430."""

    @property
    def native_value(self) -> str | None:
        model = self._value
        return f"Unico {model}" if model else None
