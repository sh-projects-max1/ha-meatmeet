"""Meatmeet sensors: base battery, and per probe temperature, ambient, battery and the five shaft sensors."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MeatmeetConfigEntry
from .entity import MeatmeetEntity, MeatmeetProbeEntity, add_probe_entities


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []
    for node_key, node in coordinator.data.items():
        entities.append(BaseBattery(coordinator, node_key))
        if node["bluetooth"] is not None:
            entities.append(SignalStrength(coordinator, node_key))
    async_add_entities(entities)
    add_probe_entities(
        entry,
        async_add_entities,
        lambda c, node, probe, n: [
            ProbeTemperature(c, node, probe, n),
            ProbeAmbient(c, node, probe, n),
            ProbeBattery(c, node, probe, n),
            *(ProbeShaft(c, node, probe, n, i) for i in range(1, 6)),
        ],
    )


class BaseBattery(MeatmeetEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_name = "Battery"

    def __init__(self, coordinator, node_key) -> None:
        super().__init__(coordinator, node_key, "battery")

    @property
    def native_value(self):
        return self.node["battery"]


class SignalStrength(MeatmeetEntity, SensorEntity):
    """How well Home Assistant hears the base over Bluetooth."""

    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_name = "Signal strength"

    def __init__(self, coordinator, node_key) -> None:
        super().__init__(coordinator, node_key, "signal_strength")

    @property
    def native_value(self):
        return self.coordinator.links[self.node_key].rssi


class ProbeSensor(MeatmeetProbeEntity, SensorEntity):
    pass


class ProbeTemperature(ProbeSensor):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, node_key, probe, n) -> None:
        super().__init__(coordinator, node_key, probe, n, "temperature", "temperature")

    @property
    def native_value(self):
        return round(self._decoded.meat, 2)


class ProbeShaft(ProbeSensor):
    """One of the five sensors along the shaft, numbered from the tip as in the app."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, node_key, probe, n, i: int) -> None:
        super().__init__(coordinator, node_key, probe, n, f"sensor_{i}", "tip" if i == 1 else f"sensor {i}")
        self._i = i

    @property
    def native_value(self):
        return self._decoded.sensors[self._i - 1]


class ProbeAmbient(ProbeSensor):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, node_key, probe, n) -> None:
        super().__init__(coordinator, node_key, probe, n, "ambient", "ambient temperature")

    @property
    def native_value(self):
        return self._decoded.ambient


class ProbeBattery(ProbeSensor):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator, node_key, probe, n) -> None:
        super().__init__(coordinator, node_key, probe, n, "battery", "battery")

    @property
    def native_value(self):
        return self._decoded.battery
