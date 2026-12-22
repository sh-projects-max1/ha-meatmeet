"""Meatmeet X Pro BBQ thermometer, read from Meatmeet's cloud."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import frames
from .api import ApiAuthError, ApiError, ApiRejected, MeatmeetApi
from .const import CONF_EMAIL, CONF_REFRESH_TOKEN, DOMAIN, SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor", "binary_sensor"]

type MeatmeetConfigEntry = ConfigEntry[MeatmeetCoordinator]


class MeatmeetCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """data[node_id] = {battery, firmware, connected, probes: {"Probe_1": Probe | None}}"""

    def __init__(self, hass: HomeAssistant, entry: MeatmeetConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.api = MeatmeetApi(
            async_get_clientsession(hass),
            entry.data[CONF_EMAIL],
            entry.data[CONF_REFRESH_TOKEN],
        )
        self.nodes: list[str] = []

    async def async_setup(self) -> None:
        try:
            await self.api.refresh()
            self.nodes = await self.api.nodes()
        except ApiAuthError as err:
            raise ConfigEntryAuthFailed from err
        except (ApiError, ApiRejected) as err:
            raise ConfigEntryNotReady("Meatmeet cloud unreachable") from err
        self._store_refresh_token()

    def _store_refresh_token(self) -> None:
        if self.api.refresh_token != self.config_entry.data[CONF_REFRESH_TOKEN]:
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, CONF_REFRESH_TOKEN: self.api.refresh_token},
            )

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            data = {n: await self._poll(n) for n in self.nodes}
        except ApiAuthError as err:
            raise ConfigEntryAuthFailed from err
        except (ApiError, ApiRejected) as err:
            raise UpdateFailed("Meatmeet cloud unreachable") from err
        self._store_refresh_token()
        return data

    async def _poll(self, node_id: str) -> dict[str, Any]:
        params = await self.api.params(node_id)
        base = params.get("Barbecue box", {})
        return {
            "battery": frames.decode_hub_battery(base.get("Hub battery level")),
            "firmware": frames.decode_firmware(base.get("Firmware version")),
            "connected": await self.api.connected(node_id),
            "probes": {
                name: frames.decode_probe(value.get("Six sensor temp"))
                for name, value in params.items()
                if name.startswith("Probe_") and isinstance(value, dict)
            },
        }


async def async_setup_entry(hass: HomeAssistant, entry: MeatmeetConfigEntry) -> bool:
    coordinator = MeatmeetCoordinator(hass, entry)
    await coordinator.async_setup()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MeatmeetConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
