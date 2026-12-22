"""Whether the Meatmeet base is connected to the cloud."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MeatmeetConfigEntry
from .entity import MeatmeetEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(Connected(coordinator, n) for n in coordinator.data)


class Connected(MeatmeetEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_name = "Connected"

    def __init__(self, coordinator, node_id) -> None:
        super().__init__(coordinator, node_id, "connected")

    @property
    def available(self) -> bool:
        return super().available and self.node["connected"] is not None

    @property
    def is_on(self):
        return self.node["connected"]
