# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""Polls one AirMaster unit."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import AirMasterClient, AirMasterError, api_supported, firmware_supported
from .const import INFO_INTERVAL, MIN_FIRMWARE, SCAN_INTERVAL
from .repairs import async_clear_mismatch, async_raise_mismatch

_LOGGER = logging.getLogger(__name__)

type AirMasterConfigEntry = ConfigEntry[AirMasterCoordinator]


class AirMasterCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """The data line every poll, and /api/info at start and every INFO_INTERVAL."""

    config_entry: AirMasterConfigEntry

    def __init__(self, hass: HomeAssistant, entry: AirMasterConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"AirMaster {entry.title}", update_interval=SCAN_INTERVAL)
        self.host: str = entry.data[CONF_HOST]
        self.serial: str = entry.unique_id or ""
        self.client = AirMasterClient(async_get_clientsession(hass), self.host)
        self.info: dict[str, Any] = {}
        self._info_at = dt_util.utcnow()

    async def _async_setup(self) -> None:
        try:
            info = await self.client.async_info()
        except AirMasterError as err:
            raise UpdateFailed(str(err)) from err
        if info.get("serial") != self.serial:
            if info.get("serial"):
                async_raise_mismatch(self.hass, self.config_entry, self.host, info["serial"])
            raise UpdateFailed(f"{self.host} answers as {info.get('serial') or 'an unnamed unit'}, not {self.serial}")
        fw = str(info.get("fw", ""))
        if not firmware_supported(fw):
            raise ConfigEntryError(f"{self.serial} runs firmware {fw or 'unknown'}; this integration needs {MIN_FIRMWARE} or later")
        if not api_supported(info.get("api")):
            raise ConfigEntryError(f"{self.serial} runs firmware {fw}, which is newer than this integration reads; update the integration")
        async_clear_mismatch(self.hass, self.config_entry)
        self._set_info(info)

    def _set_info(self, info: dict[str, Any]) -> None:
        self.info = info
        self._info_at = dt_util.utcnow()

    async def _async_update_data(self) -> dict[str, Any]:
        if dt_util.utcnow() - self._info_at >= INFO_INTERVAL:
            try:
                info = await self.client.async_info()
            except AirMasterError:
                pass  # the data read below decides whether the unit is reachable
            else:
                if info.get("serial") == self.serial:
                    self._set_info(info)
                    self._update_device()
                elif info.get("serial"):
                    # Another board answers at this address while the entry is loaded. Stop reading it as this unit;
                    # the reload fails set-up on the serial, which raises the repair.
                    self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
                    raise UpdateFailed(f"{self.host} now answers as {info['serial']}, not {self.serial}")
        try:
            return await self.client.async_data()
        except AirMasterError as err:
            raise UpdateFailed(str(err)) from err

    def _update_device(self) -> None:
        """Carry a firmware update or a new name into the device registry."""
        registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(registry, self.config_entry.entry_id):
            registry.async_update_device(device.id, sw_version=self.info.get("fw"), name=self.info.get("name") or self.serial)

    @property
    def extra_keys(self) -> set[str]:
        """The data-line keys of the extra probes the owner named: t_ceil."""
        keys = {key for key in self.data or {} if key.startswith("t_")}
        keys.update(f"t_{probe['key']}" for probe in self.info.get("probes", []) if probe.get("key"))
        return keys
