"""Diagnostics with the account, node and probe identifiers removed."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import MeatmeetConfigEntry
from .const import CONF_EMAIL, CONF_REFRESH_TOKEN

HUB_KEYS = {"BLE MAC", "SN", "Probe bond mac", "Insert probe mac"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MeatmeetConfigEntry
) -> dict[str, Any]:
    nodes = {}
    for i, node in enumerate(entry.runtime_data.data.values(), 1):
        hub = json.dumps(async_redact_data(node["hub"], HUB_KEYS))
        probes = {}
        for name, probe in node["probes"].items():
            if probe is not None:
                hub = hub.replace(probe.mac, f"<probe {probe.index} mac>")
            probes[name] = probe and {k: v for k, v in asdict(probe).items() if k != "mac"}
        nodes[f"node_{i}"] = {
            "connected": node["connected"],
            "battery": node["battery"],
            "buzzer": node["buzzer"],
            "celsius": node["celsius"],
            "probes": probes,
            "hub": json.loads(hub),
        }
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_EMAIL, CONF_REFRESH_TOKEN}),
        "options": dict(entry.options),
        "nodes": nodes,
    }
