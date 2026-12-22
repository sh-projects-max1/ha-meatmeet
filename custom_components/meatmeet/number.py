"""A probe's target temperature: set it here, 0 clears it."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MeatmeetConfigEntry, frames
from .entity import MeatmeetProbeEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        ProbeTarget(coordinator, node_id, probe, probe.removeprefix("Probe_"))
        for node_id, node in coordinator.data.items()
        for probe in node["probes"]
    )


class ProbeTarget(MeatmeetProbeEntity, NumberEntity):
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 0
    _attr_native_max_value = 120
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, node_id, probe, n) -> None:
        super().__init__(coordinator, node_id, probe, n, "target", "target")

    @property
    def native_value(self):
        return self._optimistic(self._decoded.target)

    async def async_set_native_value(self, value: float) -> None:
        await self._write(
            "Notify temp",
            frames.frame_target(self._decoded.mac, value),
            round(value, 2) or None,
        )
