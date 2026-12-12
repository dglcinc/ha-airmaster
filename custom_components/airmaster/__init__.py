# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""AirMaster air-handler units, read over HTTP on the local network."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import AirMasterConfigEntry, AirMasterCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: AirMasterConfigEntry) -> bool:
    """Set up one unit."""
    coordinator = AirMasterCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AirMasterConfigEntry) -> bool:
    """Unload one unit."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
