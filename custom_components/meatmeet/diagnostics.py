"""Diagnostics with the account, node, Bluetooth and probe identifiers removed."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import MeatmeetConfigEntry
from .const import CONF_ADDRESS, CONF_BLE_ADDRESSES, CONF_EMAIL, CONF_REFRESH_TOKEN

HUB_KEYS = {"BLE MAC", "SN", "Probe bond mac", "Insert probe mac"}
# hub frames that carry a probe address right after the length byte, also for probes not reporting now
MAC_FRAMES = ("4d45a8", "4d45a9", "4d45b0")


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MeatmeetConfigEntry
) -> dict[str, Any]:
    nodes = {}
    links = entry.runtime_data.links
    for i, (key, node) in enumerate(entry.runtime_data.data.items(), 1):
        hub = json.dumps(async_redact_data(node["hub"], HUB_KEYS))
        labels = {
            v[8:20]: "<probe mac>"
            for v in node["hub"].values()
            if isinstance(v, str) and v.startswith(MAC_FRAMES) and len(v) >= 20
        }
        labels |= {p.mac: f"<probe {p.index} mac>" for p in node["probes"].values() if p}
        for mac, label in labels.items():
            hub = hub.replace(mac, label)
        probes = {
            name: probe and {k: v for k, v in asdict(probe).items() if k != "mac"}
            for name, probe in node["probes"].items()
        }
        nodes[f"node_{i}"] = {
            "connected": node["connected"],
            "bluetooth": node["bluetooth"],
            "keep_awake": links[key].keep_awake if key in links else None,
            "usb_power": node["usb_power"],
            "reachable": node["reachable"],
            "battery": node["battery"],
            "buzzer": node["buzzer"],
            "celsius": node["celsius"],
            "probes": probes,
            "hub": json.loads(hub),
        }
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_EMAIL, CONF_REFRESH_TOKEN, CONF_ADDRESS, CONF_BLE_ADDRESSES}),
        "options": dict(entry.options),
        "nodes": nodes,
    }
