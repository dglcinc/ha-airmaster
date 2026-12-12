# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""Constants for the AirMaster integration."""

from datetime import timedelta

DOMAIN = "airmaster"

# The oldest firmware whose data line this integration is written against: 1.3.0 added the extra probes.
MIN_FIRMWARE = "1.3.0"

# The version of the unit's JSON bodies this integration reads (the firmware's README, The JSON bodies). A unit says
# its version as api, from firmware 1.3.3; a unit that says nothing is on version 1.
API_VERSION = 1

# A unit serves one request at a time and already answers its own page, so the poll is slow and never overlaps.
SCAN_INTERVAL = timedelta(seconds=30)
INFO_INTERVAL = timedelta(minutes=10)
REQUEST_TIMEOUT = 8
