"""Meatmeet X Pro BBQ thermometer, read from Meatmeet's cloud."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import frames
from .api import ApiAuthError, ApiError, ApiRejected, MeatmeetApi
from .const import (
    CONF_EMAIL,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    DOMAIN,
    SCAN_INTERVAL_SECONDS,
)

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor", "binary_sensor", "number", "switch", "select"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
# shortcut: 25 pages of 200 readings (5,000, about 10 h at 7 s) per call, raise if longer spans are needed
HISTORY_MAX_PAGES = 25

type MeatmeetConfigEntry = ConfigEntry[MeatmeetCoordinator]


class MeatmeetCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """data[node_id] = {battery, firmware, connected, probes: {"Probe_1": Probe | None}}"""

    def __init__(self, hass: HomeAssistant, entry: MeatmeetConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL_SECONDS)
            ),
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

    async def async_write(self, node_id: str, param: str, frame: str) -> None:
        if self.data[node_id]["connected"] is False:
            raise HomeAssistantError("The Meatmeet base is offline")
        try:
            await self.api.set_param(node_id, param, frame)
        except ApiAuthError as err:
            raise ConfigEntryAuthFailed from err
        except (ApiError, ApiRejected) as err:
            raise HomeAssistantError(f"Meatmeet didn't accept the change: {err}") from err
        await asyncio.sleep(3)  # the base echoes the result in about 2.5 s
        await self.async_request_refresh()

    async def _poll(self, node_id: str) -> dict[str, Any]:
        params = await self.api.params(node_id)
        base = params.get("Barbecue box", {})
        return {
            "battery": frames.decode_hub_battery(base.get("Hub battery level")),
            "firmware": frames.decode_firmware(base.get("Firmware version")),
            "buzzer": frames.decode_buzzer(base.get("Buzzer status")),
            "celsius": frames.decode_unit_celsius(base.get("Temp type")),
            "hub": base,
            "connected": await self.api.connected(node_id),
            "probes": {
                name: frames.decode_probe(value.get("Six sensor temp"))
                for name, value in params.items()
                if name.startswith("Probe_") and isinstance(value, dict)
            },
        }


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    async def get_history(call: ServiceCall) -> dict[str, Any]:
        loaded = hass.config_entries.async_loaded_entries(DOMAIN)
        if (entry_id := call.data.get("config_entry_id")) is not None:
            loaded = [e for e in loaded if e.entry_id == entry_id]
        elif len(loaded) > 1:
            raise ServiceValidationError("Several Meatmeet accounts are loaded: pass config_entry_id")
        if not loaded:
            raise ServiceValidationError("No loaded Meatmeet entry")
        coordinator = loaded[0].runtime_data
        probe = call.data["probe"]
        now = datetime.now(timezone.utc)
        # as_utc reads a time without a zone in Home Assistant's time zone, not the host's
        end = int(dt_util.as_utc(call.data.get("end", now)).timestamp())
        start = int(dt_util.as_utc(call.data.get("start", now - timedelta(hours=3))).timestamp())
        # a base is one node; the first is used
        node_id = coordinator.nodes[0]
        readings: list[tuple[int, frames.Probe]] = []
        start_id = None
        try:
            for _ in range(HISTORY_MAX_PAGES):
                page = await coordinator.api.history(node_id, probe, start, end, start_id)
                got = frames.decode_history(page)
                readings += got
                start_id = frames.history_next_id(page)
                if not start_id or (got and got[-1][0] < start):
                    break
        except (ApiAuthError, ApiError, ApiRejected) as err:
            raise HomeAssistantError(f"Meatmeet history failed: {err}") from err
        return {
            "probe": probe,
            "readings": [
                {
                    "time": datetime.fromtimestamp(ts, timezone.utc).isoformat(),
                    "meat": p.meat,
                    "tip": p.sensors[0],
                    "sensors": list(p.sensors),
                    "ambient": p.ambient,
                    "battery": p.battery,
                    "target": p.target,
                    "cooking": p.cooking,
                    "in_base": p.in_base,
                }
                for ts, p in sorted(readings, key=lambda r: r[0])
                if start <= ts <= end
            ],
        }

    hass.services.async_register(
        DOMAIN,
        "get_history",
        get_history,
        schema=vol.Schema(
            {
                vol.Required("probe"): vol.All(vol.Coerce(int), vol.Range(min=1, max=4)),
                vol.Optional("start"): cv.datetime,
                vol.Optional("end"): cv.datetime,
                vol.Optional("config_entry_id"): cv.string,
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MeatmeetConfigEntry) -> bool:
    # 0.3.0 had a binary_sensor "cooking" and a sensor "target"; the switch and number that
    # replace them reuse the unique ids, so the old registry entries would sit there orphaned.
    registry = er.async_get(hass)
    for old in er.async_entries_for_config_entry(registry, entry.entry_id):
        uid = old.unique_id
        if (old.domain == "binary_sensor" and uid.endswith("_cooking")) or (
            old.domain == "sensor" and uid.endswith("_target")
        ):
            registry.async_remove(old.entity_id)
    coordinator = MeatmeetCoordinator(hass, entry)
    await coordinator.async_setup()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload_on_interval_change))
    return True


async def _reload_on_interval_change(hass: HomeAssistant, entry: MeatmeetConfigEntry) -> None:
    # also fires when the refresh token is stored, so only reload when the interval changed
    seconds = entry.options.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL_SECONDS)
    if entry.runtime_data.update_interval != timedelta(seconds=seconds):
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: MeatmeetConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
