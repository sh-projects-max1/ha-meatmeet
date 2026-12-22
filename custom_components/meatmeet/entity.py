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
