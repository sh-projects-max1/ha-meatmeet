"""The base's cloud and Bluetooth links and USB power, and whether each probe is docked in it."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MeatmeetConfigEntry
from .entity import MeatmeetEntity, MeatmeetProbeEntity, add_probe_entities


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = []
    for node_key, node in coordinator.data.items():
        if coordinator.api is not None:
            entities.append(Connected(coordinator, node_key))
        if node["bluetooth"] is not None:
            entities.append(Bluetooth(coordinator, node_key))
        entities.append(UsbPower(coordinator, node_key))
    async_add_entities(entities)
    add_probe_entities(entry, async_add_entities, lambda c, node, probe, n: [ProbeCharging(c, node, probe, n)])


class Connected(MeatmeetEntity, BinarySensorEntity):
    """The base's link to the Meatmeet cloud."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_name = "Connected"

    def __init__(self, coordinator, node_key) -> None:
        super().__init__(coordinator, node_key, "connected")

    @property
    def available(self) -> bool:
        return super().available and self.node["connected"] is not None

    @property
    def is_on(self):
        return self.node["connected"]


class Bluetooth(MeatmeetEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Bluetooth"

    def __init__(self, coordinator, node_key) -> None:
        super().__init__(coordinator, node_key, "bluetooth")

    @property
    def is_on(self):
        return self.node["bluetooth"]


class UsbPower(MeatmeetEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PLUG
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "USB power"

    def __init__(self, coordinator, node_key) -> None:
        super().__init__(coordinator, node_key, "usb_power")

    @property
    def available(self) -> bool:
        return super().available and self.node["usb_power"] is not None

    @property
    def is_on(self):
        return self.node["usb_power"]


class ProbeCharging(MeatmeetProbeEntity, BinarySensorEntity):
    """The app calls a docked probe "charging"."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator, node_key, probe, n) -> None:
        super().__init__(coordinator, node_key, probe, n, "charging", "charging")

    @property
    def is_on(self):
        return self._decoded.in_base
