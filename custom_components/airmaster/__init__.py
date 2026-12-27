# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""AirMaster air-handler units, read over HTTP on the local network."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import AirMasterConfigEntry, AirMasterCoordinator
from .frontend import async_register_card, async_register_panel, async_remove_panel
from .repairs import async_clear_mismatch

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the card once, before any unit is set up."""
    await async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AirMasterConfigEntry) -> bool:
    """Set up one unit."""
    coordinator = AirMasterCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AirMasterConfigEntry) -> bool:
    """Unload one unit. The sidebar panel goes with the last one."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    # This entry is already out of the loaded list: its state is unload-in-progress.
    if unloaded and not hass.config_entries.async_loaded_entries(DOMAIN):
        async_remove_panel(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: AirMasterConfigEntry) -> None:
    """A deleted unit takes its repair with it."""
    async_clear_mismatch(hass, entry)
