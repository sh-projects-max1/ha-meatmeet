"""The Bluetooth link to one Meatmeet base. Home Assistant's Bluetooth and bleak are imported here only."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from time import monotonic

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from . import frames

_LOGGER = logging.getLogger(__name__)
CHAR = "0000f5a1-0000-1000-8000-00805f9b34fb"
CONNECT_EVERY = 10  # seconds between attempts
HEARTBEAT_EVERY = 15
PUSH_EVERY = 1
# firmware, buzzer, unit, battery, USB power
QUERIES = ("0100", "0200", "0300", "0600", "0700")
KEEP_AWAKE_QUERIES = ("0300", "0600", "0700")  # the unit query is the one that keeps the base awake


class MeatmeetBle:
    def __init__(self, hass: HomeAssistant, address: str, on_update: Callable[[], None]) -> None:
        self.hass = hass
        self.address = address
        self._on_update = on_update
        self.probes: dict[str, frames.Probe] = {}
        self.firmware: str | None = None
        self.buzzer: bool | None = None
        self.celsius: bool | None = None
        self.battery: int | None = None
        self.usb_power: bool | None = None
        self.connected = False
        self.keep_awake = True
        self._client: BleakClientWithServiceCache | None = None
        self._connecting = False
        self._stopped = False
        self._last_attempt = float("-inf")
        self._last_push = float("-inf")
        self._push_handle: asyncio.TimerHandle | None = None
        self._lock = asyncio.Lock()
        self._cancel_callback: Callable[[], None] | None = None
        self._tasks: set[asyncio.Task] = set()
        self._heartbeat: asyncio.Task | None = None

    @classmethod
    def available(cls, hass: HomeAssistant, address: str) -> bool:
        return (
            bluetooth.DOMAIN in hass.config.components
            and bluetooth.async_ble_device_from_address(hass, address, connectable=True) is not None
        )

    @property
    def rssi(self) -> int | None:
        info = bluetooth.async_last_service_info(self.hass, self.address, connectable=False)
        return info.rssi if info else None

    async def async_start(self) -> None:
        self._cancel_callback = bluetooth.async_register_callback(
            self.hass,
            self._advertised,
            BluetoothCallbackMatcher(address=self.address, connectable=True),
            BluetoothScanningMode.ACTIVE,
        )
        if self._device() is not None:
            self._schedule_connect()

    async def async_stop(self) -> None:
        self._stopped = True
        if self._cancel_callback:
            self._cancel_callback()
        if self._push_handle:
            self._push_handle.cancel()
        for task in (*self._tasks, self._heartbeat):
            if task:
                task.cancel()
        client, self._client = self._client, None
        self.connected = False
        if client:
            try:
                await client.disconnect()
            except (BleakError, TimeoutError) as err:
                _LOGGER.debug("Disconnect failed: %s", type(err).__name__)

    def _device(self):
        return bluetooth.async_ble_device_from_address(self.hass, self.address, connectable=True)

    def _advertised(self, info: BluetoothServiceInfoBleak, change: BluetoothChange) -> None:
        self._schedule_connect()

    def _schedule_connect(self) -> None:
        if (
            self._stopped
            or self.connected
            or self._connecting
            or monotonic() - self._last_attempt < CONNECT_EVERY
        ):
            return
        self._connecting = True
        self._last_attempt = monotonic()
        task = self.hass.async_create_background_task(self._connect(), "meatmeet_ble_connect")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _connect(self) -> None:
        client = None
        try:
            if (device := self._device()) is None:
                return
            client = await establish_connection(
                BleakClientWithServiceCache,
                device,
                "Meatmeet",
                disconnected_callback=self._disconnected,
                ble_device_callback=self._device,
            )
            await client.start_notify(CHAR, self._notified)
            self._client = client
            self.connected = True
            self._on_update()
            self._heartbeat = self.hass.async_create_background_task(
                self._heartbeat_loop(), "meatmeet_ble_heartbeat"
            )
            for query in QUERIES:
                await self.write(f"4d45{query}")
                await asyncio.sleep(0.2)
        except (BleakError, HomeAssistantError, TimeoutError, EOFError) as err:
            _LOGGER.debug("Bluetooth connect failed: %s", type(err).__name__)
            if client:
                try:
                    await client.disconnect()
                except (BleakError, TimeoutError):
                    pass
        finally:
            self._connecting = False

    def _disconnected(self, client) -> None:
        if self._stopped:
            return
        self.connected = False
        self._client = None
        if self._heartbeat:
            self._heartbeat.cancel()
        self._on_update()

    def _notified(self, _sender, data: bytearray) -> None:
        frame = frames.split_notification(bytes(data))
        if frame is None:
            _LOGGER.debug("Dropped a Bluetooth notification of %d bytes", len(data))
            return
        match bytes.fromhex(frame)[2]:
            case frames.PROBE_COMMAND:
                if probe := frames.decode_probe(frame):
                    self.probes[f"Probe_{probe.index}"] = probe
            case 0x81:
                self.firmware = frames.decode_firmware(frame)
            case 0x82:
                self.buzzer = frames.decode_buzzer(frame)
            case 0x83:
                self.celsius = frames.decode_unit_celsius(frame)
            case 0x86:
                self.battery = frames.decode_hub_battery(frame)
            case 0x87:
                self.usb_power = frames.decode_usb_power(frame)
            case _:
                return
        self._push()

    def _push(self) -> None:
        """Tell the coordinator at most once per second: now if it's been quiet, else at the next second."""
        if self._push_handle:
            return
        loop = self.hass.loop
        wait = self._last_push + PUSH_EVERY - loop.time()
        if wait <= 0:
            self._flush()
        else:
            self._push_handle = loop.call_later(wait, self._flush)

    def _flush(self) -> None:
        self._push_handle = None
        self._last_push = self.hass.loop.time()
        self._on_update()

    @property
    def wants_heartbeat(self) -> bool:
        # with every probe docked the base is allowed to sleep
        return self.keep_awake and not (
            self.probes and all(p.in_base for p in self.probes.values())
        )

    async def _heartbeat_loop(self) -> None:
        while True:
            await asyncio.sleep(HEARTBEAT_EVERY)
            if self.wants_heartbeat:
                try:
                    for query in KEEP_AWAKE_QUERIES:
                        await self.write(f"4d45{query}")
                except HomeAssistantError as err:
                    _LOGGER.debug("Heartbeat failed: %s", err)

    async def write(self, frame: str) -> None:
        async with self._lock:
            if self._client is None:
                raise HomeAssistantError("Bluetooth write to the Meatmeet base failed")
            try:
                await self._client.write_gatt_char(CHAR, bytes.fromhex(frame), response=True)
            except (BleakError, TimeoutError, EOFError) as err:
                raise HomeAssistantError("Bluetooth write to the Meatmeet base failed") from err
