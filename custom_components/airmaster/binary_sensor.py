# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""The six thermostat calls the Unico control board reports."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AirMasterConfigEntry
from .entity import AirMasterEntity

CALLS = ("g", "y1", "y2", "w1", "w2", "e")


async def async_setup_entry(hass: HomeAssistant, entry: AirMasterConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the calls of one unit."""
    async_add_entities(AirMasterCall(entry.runtime_data, key) for key in CALLS)


class AirMasterCall(AirMasterEntity, BinarySensorEntity):
    """One call: on while the thermostat asks for it."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._attr_translation_key = key

    @property
    def is_on(self) -> bool | None:
        value = self._value
        return None if value is None else bool(value)
