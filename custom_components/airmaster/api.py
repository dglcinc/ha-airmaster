# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""The two unauthenticated reads an AirMaster unit offers: /api/info and the data line."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

import aiohttp

from .const import API_VERSION, MIN_FIRMWARE, REQUEST_TIMEOUT

# One lock per host, shared by the config flow and the coordinator: a unit serves one request at a time.
_LOCKS: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


class AirMasterError(Exception):
    """The unit did not answer, or answered with something other than its JSON."""


def clean_host(value: str) -> str:
    """Reduce what a person typed, such as http://kitchen.local/, to a host."""
    host = value.strip()
    if "://" in host:
        host = host.split("://", 1)[1]
    return host.split("/", 1)[0]


def version_tuple(version: str) -> tuple[int, ...]:
    """Turn 1.3.2 into (1, 3, 2). Anything unreadable sorts as oldest."""
    try:
        return tuple(int(part) for part in version.strip().split("."))
    except ValueError:
        return (0,)


def firmware_supported(version: str) -> bool:
    """Whether a unit on this firmware can be read."""
    return version_tuple(version) >= version_tuple(MIN_FIRMWARE)


def api_supported(api: Any) -> bool:
    """Whether the unit's JSON bodies are a version this integration reads. A unit before 1.3.3 states none."""
    try:
        return int(api or API_VERSION) <= API_VERSION
    except (TypeError, ValueError):
        return False


class AirMasterClient:
    """Reads one unit. Read-only: it never logs in and never posts."""

    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        self.host = host
        self._session = session

    async def _get(self, path: str) -> dict[str, Any]:
        try:
            async with (
                _LOCKS[self.host],
                self._session.get(
                    f"http://{self.host}{path}",
                    headers={"Accept": "application/json"},
                    timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                ) as response,
            ):
                response.raise_for_status()
                body = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise AirMasterError(f"{self.host}{path}: {err!r}") from err
        if not isinstance(body, dict):
            raise AirMasterError(f"{self.host}{path}: not a JSON object")
        return body

    async def async_info(self) -> dict[str, Any]:
        """Serial, name, firmware version and the probes the owner named."""
        return await self._get("/api/info")

    async def async_data(self) -> dict[str, Any]:
        """The data line. A reading the unit could not take is absent."""
        return await self._get("/data")
