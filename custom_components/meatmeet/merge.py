"""Overlay the Bluetooth link's readings on the cloud's. No Home Assistant imports, so it tests alone."""

from __future__ import annotations

from typing import Any

LINK_KEYS = ("battery", "firmware", "buzzer", "celsius", "usb_power")


def merge(cloud_node: dict[str, Any] | None, link: Any) -> dict[str, Any]:
    """One node's data. `link` has connected, probes and LINK_KEYS, or is None."""
    node: dict[str, Any] = {
        "battery": None,
        "firmware": None,
        "buzzer": None,
        "celsius": None,
        "usb_power": None,
        "hub": {},
        "connected": None,
        **(cloud_node or {}),
    }
    node["probes"] = dict(node.get("probes") or {})
    node["bluetooth"] = None if link is None else link.connected
    if node["bluetooth"]:
        for key in LINK_KEYS:
            if (value := getattr(link, key)) is not None:
                node[key] = value
        node["probes"].update(link.probes)
    node["reachable"] = node["bluetooth"] is True or (
        cloud_node is not None and node["connected"] is not False
    )
    return node
