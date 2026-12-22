"""Start and stop a probe's cook, and the base's buzzer."""

from __future__ import annotations

import time

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MeatmeetConfigEntry, frames
from .entity import MeatmeetEntity, MeatmeetProbeEntity

# On this model the app also uses the "Buzzer status" param as its mailbox for cook start/stop.
COMMAND_PARAM = "Buzzer status"


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = []
    for node_id, node in coordinator.data.items():
        entities.append(Buzzer(coordinator, node_id))
        entities += (
            ProbeCooking(coordinator, node_id, probe, probe.removeprefix("Probe_"))
            for probe in node["probes"]
        )
    async_add_entities(entities)


class Buzzer(MeatmeetEntity, SwitchEntity):
    _attr_name = "Buzzer"
    _attr_icon = "mdi:volume-high"

    def __init__(self, coordinator, node_id) -> None:
        super().__init__(coordinator, node_id, "buzzer")

    @property
    def available(self) -> bool:
        return super().available and self.node["buzzer"] is not None

    @property
    def is_on(self):
        return self._optimistic(self.node["buzzer"])

    async def async_turn_on(self, **kwargs) -> None:
        await self._write(COMMAND_PARAM, frames.frame_buzzer(True), True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._write(COMMAND_PARAM, frames.frame_buzzer(False), False)


class ProbeCooking(MeatmeetProbeEntity, SwitchEntity):
    def __init__(self, coordinator, node_id, probe, n) -> None:
        super().__init__(coordinator, node_id, probe, n, "cooking", "cooking")
        self._n = n

    @property
    def is_on(self):
        return self._optimistic(self._decoded.cooking)

    async def async_turn_on(self, **kwargs) -> None:
        if self.node["connected"] is False:
            raise HomeAssistantError("The Meatmeet base is offline")
        if self._decoded.in_base:
            raise HomeAssistantError(f"Take probe {self._n} out of the base first")
        if self._decoded.target is None:
            raise HomeAssistantError(f"Set a target for probe {self._n} first")
        await self._write(
            COMMAND_PARAM, frames.frame_cook_start(self._decoded.mac, int(time.time())), True
        )

    async def async_turn_off(self, **kwargs) -> None:
        await self._write(COMMAND_PARAM, frames.frame_cook_stop(self._decoded.mac), False)
