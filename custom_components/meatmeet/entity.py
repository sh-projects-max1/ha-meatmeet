"""Shared base for Meatmeet entities."""

from __future__ import annotations

from collections.abc import Callable
from time import monotonic

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import MeatmeetConfigEntry, MeatmeetCoordinator, base_device_info
from .const import DOMAIN


class MeatmeetEntity(CoordinatorEntity[MeatmeetCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: MeatmeetCoordinator, node_key: str, key: str) -> None:
        super().__init__(coordinator)
        self.node_key = node_key
        self._pending: tuple[object, float] | None = None
        self._attr_unique_id = f"{node_key}_{key}"
        self._attr_device_info = base_device_info(node_key, coordinator.data[node_key]["firmware"])

    @property
    def node(self) -> dict:
        return self.coordinator.data[self.node_key]

    def _optimistic(self, decoded):
        """The value just written until the data agrees with it or 20 s pass (frames lag ~10 s)."""
        if self._pending is None:
            return decoded
        value, expiry = self._pending
        if decoded == value or monotonic() > expiry:
            self._pending = None
            return decoded
        return value

    async def _write(self, param: str, frame: str, value) -> None:
        self._pending = (value, monotonic() + 20)
        self.async_write_ha_state()
        try:
            await self.coordinator.async_write(self.node_key, param, frame)
        except Exception:
            self._pending = None
            self.async_write_ha_state()
            raise


class MeatmeetProbeEntity(MeatmeetEntity):
    """A per-probe entity on its own device: unavailable when the probe isn't reporting or the base is unreachable."""

    def __init__(self, coordinator, node_key, probe: str, n: str, key: str, name: str) -> None:
        super().__init__(coordinator, node_key, f"{probe}_{key}")
        self._probe = probe
        self._attr_name = name.capitalize()
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{node_key}_{probe}")},
            name=f"Meatmeet Probe {n}",
            manufacturer="Meatmeet",
            model="Probe",
            via_device=(DOMAIN, node_key),
        )

    @property
    def _decoded(self):
        return self.node["probes"].get(self._probe)

    @property
    def available(self) -> bool:
        return (
            super().available
            and self._decoded is not None
            and self.node["reachable"]
        )


def add_probe_entities(
    entry: MeatmeetConfigEntry,
    async_add_entities: AddEntitiesCallback,
    make: Callable[[MeatmeetCoordinator, str, str, str], list[Entity]],
) -> None:
    """Add make(coordinator, node_key, probe, n) for every probe now and for any that shows up later."""
    coordinator = entry.runtime_data
    seen: set[tuple[str, str]] = set()

    @callback
    def add_new() -> None:
        new: list[Entity] = []
        for node_key, node in coordinator.data.items():
            for probe in node["probes"]:
                if (node_key, probe) not in seen:
                    seen.add((node_key, probe))
                    new += make(coordinator, node_key, probe, probe.removeprefix("Probe_"))
        if new:
            async_add_entities(new)

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))
