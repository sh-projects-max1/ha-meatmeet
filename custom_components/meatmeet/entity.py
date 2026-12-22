"""Shared base for Meatmeet entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import MeatmeetCoordinator
from .const import DOMAIN


class MeatmeetEntity(CoordinatorEntity[MeatmeetCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: MeatmeetCoordinator, node_id: str, key: str) -> None:
        super().__init__(coordinator)
        self.node_id = node_id
        self._attr_unique_id = f"{node_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, node_id)},
            name="Meatmeet",
            manufacturer="Meatmeet",
            model="X Pro",
            sw_version=coordinator.data[node_id]["firmware"],
        )

    @property
    def node(self) -> dict:
        return self.coordinator.data[self.node_id]


class MeatmeetProbeEntity(MeatmeetEntity):
    """A per-probe entity: unavailable when the probe isn't reporting or the base is offline."""

    def __init__(self, coordinator, node_id, probe: str, n: str, key: str, name: str) -> None:
        super().__init__(coordinator, node_id, f"{probe}_{key}")
        self._probe = probe
        self._attr_name = f"Probe {n} {name}"

    @property
    def _decoded(self):
        return self.node["probes"].get(self._probe)

    @property
    def available(self) -> bool:
        return (
            super().available
            and self._decoded is not None
            and self.node["connected"] is not False
        )
