"""Whether the Meatmeet base is connected to the cloud, and whether each probe is docked in it."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MeatmeetConfigEntry
from .entity import MeatmeetEntity, MeatmeetProbeEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = []
    for node_id, node in coordinator.data.items():
        entities.append(Connected(coordinator, node_id))
        entities += (
            ProbeCharging(coordinator, node_id, probe, probe.removeprefix("Probe_"))
            for probe in node["probes"]
        )
    async_add_entities(entities)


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


class ProbeCharging(MeatmeetProbeEntity, BinarySensorEntity):
    """The app calls a docked probe "charging"."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator, node_id, probe, n) -> None:
        super().__init__(coordinator, node_id, probe, n, "charging", "charging")

    @property
    def is_on(self):
        return self._decoded.in_base
