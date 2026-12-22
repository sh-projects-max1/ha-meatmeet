"""Start and stop a probe's cook, the base's buzzer, and keeping the base awake."""

from __future__ import annotations

import time

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import MeatmeetConfigEntry, frames
from .entity import MeatmeetEntity, MeatmeetProbeEntity, add_probe_entities

# On this model the app also uses the "Buzzer status" param as its mailbox for cook start/stop.
COMMAND_PARAM = "Buzzer status"


async def async_setup_entry(
    hass: HomeAssistant, entry: MeatmeetConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = []
    for node_key, node in coordinator.data.items():
        entities.append(Buzzer(coordinator, node_key))
        if node["bluetooth"] is not None:
            entities.append(KeepAwake(coordinator, node_key))
    async_add_entities(entities)
    add_probe_entities(entry, async_add_entities, lambda c, node, probe, n: [ProbeCooking(c, node, probe, n)])


class Buzzer(MeatmeetEntity, SwitchEntity):
    _attr_name = "Buzzer"
    _attr_icon = "mdi:volume-high"

    def __init__(self, coordinator, node_key) -> None:
        super().__init__(coordinator, node_key, "buzzer")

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


class KeepAwake(MeatmeetEntity, SwitchEntity, RestoreEntity):
    """Keeps the base from switching itself off after 30 idle minutes while it's on Bluetooth."""

    _attr_name = "Keep awake"
    _attr_icon = "mdi:sleep-off"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, node_key) -> None:
        super().__init__(coordinator, node_key, "keep_awake")
        self._link = coordinator.links[node_key]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state == "off":
            self._link.keep_awake = False

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self):
        return self._link.keep_awake

    async def async_turn_on(self, **kwargs) -> None:
        self._link.keep_awake = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        self._link.keep_awake = False
        self.async_write_ha_state()


class ProbeCooking(MeatmeetProbeEntity, SwitchEntity):
    def __init__(self, coordinator, node_key, probe, n) -> None:
        super().__init__(coordinator, node_key, probe, n, "cooking", "cooking")
        self._n = n

    @property
    def is_on(self):
        return self._optimistic(self._decoded.cooking)

    async def async_turn_on(self, **kwargs) -> None:
        if not self.node["reachable"]:
            raise HomeAssistantError("The Meatmeet base isn't reachable")
        if self._decoded.in_base:
            raise HomeAssistantError(f"Take probe {self._n} out of the base first")
        if self._decoded.target is None:
            raise HomeAssistantError(f"Set a target for probe {self._n} first")
        await self._write(
            COMMAND_PARAM, frames.frame_cook_start(self._decoded.mac, int(time.time())), True
        )

    async def async_turn_off(self, **kwargs) -> None:
        await self._write(COMMAND_PARAM, frames.frame_cook_stop(self._decoded.mac), False)
