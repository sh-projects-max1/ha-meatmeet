"""Meatmeet X Pro BBQ thermometer, over Bluetooth and/or Meatmeet's cloud."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from time import monotonic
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
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import frames
from .api import ApiAuthError, ApiError, ApiRejected, MeatmeetApi
from .ble import MeatmeetBle
from .const import (
    CONF_ADDRESS,
    CONF_BLE_ADDRESSES,
    CONF_EMAIL,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    DOMAIN,
    SCAN_INTERVAL_SECONDS,
)
from .merge import merge

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor", "binary_sensor", "number", "switch", "select"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
# shortcut: 25 pages of 200 readings (5,000, about 10 h at 7 s) per call, raise if longer spans are needed
HISTORY_MAX_PAGES = 25
CLOUD_POLL_WITH_LINK = 60  # seconds: the cloud is only the backup while Bluetooth is connected
FIRST_TELEMETRY_WAIT = 15

type MeatmeetConfigEntry = ConfigEntry[MeatmeetCoordinator]


def base_device_info(node_key: str, firmware: str | None) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, node_key)},
        name="Meatmeet",
        manufacturer="Meatmeet",
        model="X Pro",
        sw_version=firmware,
    )


class MeatmeetCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """data[node_key] = merge() of the cloud's node and the Bluetooth link.

    node_key is the cloud's node id for account entries, the base's address for Bluetooth-only ones.
    """

    def __init__(self, hass: HomeAssistant, entry: MeatmeetConfigEntry) -> None:
        account = CONF_EMAIL in entry.data
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL_SECONDS)
            )
            if account
            else None,
        )
        self.api = (
            MeatmeetApi(
                async_get_clientsession(hass), entry.data[CONF_EMAIL], entry.data[CONF_REFRESH_TOKEN]
            )
            if account
            else None
        )
        self.nodes: list[str] = [] if account else [entry.data[CONF_ADDRESS]]
        self.links: dict[str, MeatmeetBle] = {}
        self._cloud: dict[str, dict[str, Any]] = {}
        self._last_poll = 0.0
        self._first_telemetry = asyncio.Event()

    async def async_setup(self) -> None:
        if self.api is None:
            address = self.nodes[0]
            if not MeatmeetBle.available(self.hass, address):
                raise ConfigEntryNotReady("The Meatmeet base isn't in Bluetooth range")
            await self._start_link(address, address)
            if not any(link.probes for link in self.links.values()):
                # probes are added when they appear, so a quiet base doesn't fail the setup
                with suppress(TimeoutError):
                    async with asyncio.timeout(FIRST_TELEMETRY_WAIT):
                        await self._first_telemetry.wait()
            self._publish()
            return
        try:
            await self.api.refresh()
            self.nodes = await self.api.nodes()
        except ApiAuthError as err:
            raise ConfigEntryAuthFailed from err
        except (ApiError, ApiRejected) as err:
            raise ConfigEntryNotReady("Meatmeet cloud unreachable") from err
        self._store_refresh_token()

    async def async_stop(self) -> None:
        for link in self.links.values():
            await link.async_stop()

    def _store_refresh_token(self) -> None:
        if self.api.refresh_token != self.config_entry.data[CONF_REFRESH_TOKEN]:
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, CONF_REFRESH_TOKEN: self.api.refresh_token},
            )

    def _merged(self) -> dict[str, dict[str, Any]]:
        return {n: merge(self._cloud.get(n), self.links.get(n)) for n in self.nodes}

    def _publish(self) -> None:
        # not async_set_updated_data: that restarts the poll timer, which 1 s pushes would starve
        self.data = self._merged()
        self.async_update_listeners()

    def _link_up(self) -> bool:
        return any(link.connected for link in self.links.values())

    def _on_link_update(self) -> None:
        self._publish()
        if any(link.probes for link in self.links.values()):
            self._first_telemetry.set()

    async def _start_link(self, node_key: str, address: str) -> None:
        link = MeatmeetBle(self.hass, address, self._on_link_update)
        self.links[node_key] = link
        await link.async_start()

    async def _ensure_links(self) -> None:
        found = {
            node: address
            for node, data in self._cloud.items()
            if (address := frames.normalize_address(data["hub"].get("BLE MAC")))
        }
        addresses = sorted(found.values())
        if addresses != self.config_entry.data.get(CONF_BLE_ADDRESSES):
            self.hass.config_entries.async_update_entry(
                self.config_entry, data={**self.config_entry.data, CONF_BLE_ADDRESSES: addresses}
            )
        if "bluetooth" not in self.hass.config.components:
            return
        for node, address in found.items():
            if node not in self.links:
                await self._start_link(node, address)

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        if self._cloud and self._link_up() and monotonic() - self._last_poll < CLOUD_POLL_WITH_LINK:
            return self._merged()
        try:
            cloud = {n: await self._poll(n) for n in self.nodes}
        except ApiAuthError as err:
            raise ConfigEntryAuthFailed from err
        except (ApiError, ApiRejected) as err:
            if self._link_up():
                return self._merged()
            raise UpdateFailed("Meatmeet cloud unreachable") from err
        self._cloud = cloud
        self._last_poll = monotonic()
        self._store_refresh_token()
        await self._ensure_links()
        return self._merged()

    async def async_write(self, node_key: str, param: str, frame: str) -> None:
        link = self.links.get(node_key)
        if link and link.connected:
            await link.write(frame)
            await asyncio.sleep(0.5)  # the base's ack and new state arrive within about 0.15 s
            self._publish()
            return
        if node_key not in self._cloud or self.data[node_key]["connected"] is False:
            raise HomeAssistantError("The Meatmeet base isn't reachable")
        try:
            await self.api.set_param(node_key, param, frame)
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
            "usb_power": frames.decode_usb_power(base.get("Hub charge status")),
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
            loaded = [e for e in loaded if e.runtime_data.api is not None]
            if len(loaded) != 1:
                raise ServiceValidationError("Several Meatmeet accounts are loaded: pass config_entry_id")
        if not loaded:
            raise ServiceValidationError("No loaded Meatmeet entry")
        coordinator = loaded[0].runtime_data
        if coordinator.api is None:
            raise ServiceValidationError("History needs the Meatmeet account")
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
    entry.async_on_unload(coordinator.async_stop)  # also runs if the setup below fails
    await coordinator.async_setup()
    if coordinator.api is not None:
        await coordinator.async_config_entry_first_refresh()
        entry.async_on_unload(entry.add_update_listener(_reload_on_interval_change))
    entry.runtime_data = coordinator
    # probe devices point at this one, so it has to exist before the platforms add them
    devices = dr.async_get(hass)
    for node_key, node in coordinator.data.items():
        devices.async_get_or_create(
            config_entry_id=entry.entry_id, **base_device_info(node_key, node["firmware"])
        )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _reload_on_interval_change(hass: HomeAssistant, entry: MeatmeetConfigEntry) -> None:
    # also fires when the refresh token is stored, so only reload when the interval changed
    seconds = entry.options.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL_SECONDS)
    if entry.runtime_data.update_interval != timedelta(seconds=seconds):
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: MeatmeetConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
