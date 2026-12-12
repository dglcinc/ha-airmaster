# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""What every AirMaster entity shares: the device and the unique id."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AirMasterCoordinator


class AirMasterEntity(CoordinatorEntity[AirMasterCoordinator]):
    """One key of a unit's data line."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AirMasterCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{coordinator.serial}_{key}"
        info = coordinator.info
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.serial)},
            name=info.get("name") or coordinator.serial,
            manufacturer="DL",
            model="AirMaster",
            serial_number=coordinator.serial,
            sw_version=info.get("fw"),
            configuration_url=f"http://{coordinator.host}/",
        )

    @property
    def _value(self) -> float | int | None:
        """The reading, or None when the unit left it out."""
        value = self.coordinator.data.get(self._key)
        return value if isinstance(value, (int, float)) else None
