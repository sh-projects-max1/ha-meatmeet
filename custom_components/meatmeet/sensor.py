"""Meatmeet sensors: base battery, and per probe temperature, ambient, battery and the five shaft sensors."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MeatmeetConfigEntry
from .entity import MeatmeetEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []
    for node_id, node in coordinator.data.items():
        entities.append(BaseBattery(coordinator, node_id))
        for probe in node["probes"]:
            n = probe.removeprefix("Probe_")
            entities += [
                ProbeTemperature(coordinator, node_id, probe, n),
                ProbeAmbient(coordinator, node_id, probe, n),
                ProbeBattery(coordinator, node_id, probe, n),
                *(ProbeShaft(coordinator, node_id, probe, n, i) for i in range(1, 6)),
            ]
    async_add_entities(entities)


class BaseBattery(MeatmeetEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_name = "Battery"

    def __init__(self, coordinator, node_id) -> None:
        super().__init__(coordinator, node_id, "battery")

    @property
    def native_value(self):
        return self.node["battery"]


class ProbeSensor(MeatmeetEntity, SensorEntity):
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


class ProbeTemperature(ProbeSensor):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, node_id, probe, n) -> None:
        super().__init__(coordinator, node_id, probe, n, "temperature", "temperature")

    @property
    def native_value(self):
        return round(self._decoded.meat, 2)


class ProbeShaft(ProbeSensor):
    """One of the five sensors along the shaft, numbered from the tip as in the app."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, node_id, probe, n, i: int) -> None:
        super().__init__(coordinator, node_id, probe, n, f"sensor_{i}", "tip" if i == 1 else f"sensor {i}")
        self._i = i

    @property
    def native_value(self):
        return self._decoded.sensors[self._i - 1]


class ProbeAmbient(ProbeSensor):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, node_id, probe, n) -> None:
        super().__init__(coordinator, node_id, probe, n, "ambient", "ambient temperature")

    @property
    def native_value(self):
        return self._decoded.ambient


class ProbeBattery(ProbeSensor):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator, node_id, probe, n) -> None:
        super().__init__(coordinator, node_id, probe, n, "battery", "battery")

    @property
    def native_value(self):
        return self._decoded.battery
