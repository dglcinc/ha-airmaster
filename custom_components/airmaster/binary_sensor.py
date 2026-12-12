# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""The six thermostat calls the Unico control board reports, and whether the board is reporting at all."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AirMasterConfigEntry
from .entity import AirMasterEntity

CALLS = ("g", "y1", "y2", "w1", "w2", "e")

# The unit's own id for the control board entity. The data-line key it reads is scb_age.
BOARD = "scb"
BOARD_AGE = "scb_age"


async def async_setup_entry(hass: HomeAssistant, entry: AirMasterConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the calls of one unit."""
    async_add_entities(AirMasterCall(entry.runtime_data, key) for key in CALLS)
    async_add_entities([AirMasterBoard(entry.runtime_data)])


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


class AirMasterBoard(AirMasterEntity, BinarySensorEntity):
    """The Unico control board: on while the unit hears it.

    The unit drops every control-board key from its data line, scb_age among them, once the board has sent nothing
    for 10 seconds. The unit's own page reads the same key for its "No data from the Unico control board" warning.
    """

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = BOARD

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, BOARD)

    @property
    def is_on(self) -> bool:
        return BOARD_AGE in self.coordinator.data
