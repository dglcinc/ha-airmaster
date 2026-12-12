# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""Diagnostics: the unit's two JSON bodies, without the network's names."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .coordinator import AirMasterConfigEntry

TO_REDACT = {"ssid", "group", "mqtt_host", "mqtt_user", "ap"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: AirMasterConfigEntry) -> dict[str, Any]:
    """Return what the unit last answered."""
    coordinator = entry.runtime_data
    return {"host": coordinator.host, "info": async_redact_data(coordinator.info, TO_REDACT), "data": coordinator.data}
