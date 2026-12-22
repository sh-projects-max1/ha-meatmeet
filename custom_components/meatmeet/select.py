"""A probe's doneness preset, and the base's display unit."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import MeatmeetConfigEntry, frames
from .entity import MeatmeetEntity, MeatmeetProbeEntity

CUSTOM = "Custom"
PRESET_TEMPS = dict(frames.PRESETS)
UNITS = ["°C", "°F"]


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = []
    for node_id, node in coordinator.data.items():
        entities.append(DisplayUnit(coordinator, node_id))
        entities += (
            ProbePreset(coordinator, node_id, probe, probe.removeprefix("Probe_"))
            for probe in node["probes"]
        )
    async_add_entities(entities)


class DisplayUnit(MeatmeetEntity, SelectEntity):
    """Only the base's own screen; Home Assistant keeps its own units."""

    _attr_name = "Display unit"
    _attr_options = UNITS

    def __init__(self, coordinator, node_id) -> None:
        super().__init__(coordinator, node_id, "display_unit")

    @property
    def available(self) -> bool:
        return super().available and self.node["celsius"] is not None

    @property
    def current_option(self):
        return UNITS[0 if self._optimistic(self.node["celsius"]) else 1]

    async def async_select_option(self, option: str) -> None:
        celsius = option == UNITS[0]
        await self._write("Temp type", frames.frame_unit(celsius), celsius)


class ProbePreset(MeatmeetProbeEntity, SelectEntity, RestoreEntity):
    _attr_options = [label for label, _ in frames.PRESETS] + [CUSTOM]

    def __init__(self, coordinator, node_id, probe, n) -> None:
        super().__init__(coordinator, node_id, probe, n, "preset", "preset")
        self._last: str | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state in PRESET_TEMPS:
            self._last = last.state

    @property
    def current_option(self):
        target = self._optimistic(self._decoded.target)
        if target is not None and self._last in PRESET_TEMPS and PRESET_TEMPS[self._last] == target:
            return self._last
        return CUSTOM

    async def async_select_option(self, option: str) -> None:
        if option == CUSTOM:
            return
        self._last = option
        await self._write(
            "Notify temp",
            frames.frame_target(self._decoded.mac, PRESET_TEMPS[option]),
            float(PRESET_TEMPS[option]),
        )
