"""Fixtures for the tests that need Home Assistant (tests/ deliberately has none)."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from custom_components.meatmeet.ble import MeatmeetBle

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Without this Home Assistant cannot see custom_components/ at all."""
    yield


class FakeLink(MeatmeetBle):
    """The real notification handling and state, without a Bluetooth stack."""

    instances: list[FakeLink] = []
    start_connected = False
    start_frames: list[str] = []

    def __init__(self, hass, address, on_update) -> None:
        super().__init__(hass, address, on_update)
        self.writes: list[str] = []
        self.started = self.stopped = False
        FakeLink.instances.append(self)

    @classmethod
    def available(cls, hass, address) -> bool:
        return True

    @property
    def rssi(self):
        return -60

    async def async_start(self) -> None:
        self.started = True
        if FakeLink.start_connected:
            self.connected = True
            for frame in FakeLink.start_frames:
                self.feed(frame)

    async def async_stop(self) -> None:
        self.stopped = True

    async def write(self, frame: str) -> None:
        self.writes.append(frame)

    def feed(self, frame_hex: str) -> None:
        """A notification arrives and the coordinator is told at once."""
        self._notified(None, bytes.fromhex(frame_hex))
        if self._push_handle:
            self._push_handle.cancel()
            self._flush()

    def set_connected(self, connected: bool) -> None:
        self.connected = connected
        self._on_update()


@pytest.fixture(autouse=True)
def fake_link(hass):
    """Every test gets the fake class; bluetooth counts as loaded so links get created."""
    FakeLink.instances, FakeLink.start_connected, FakeLink.start_frames = [], False, []
    hass.config.components |= {"bluetooth", "bluetooth_adapters"}
    with patch("custom_components.meatmeet.MeatmeetBle", FakeLink):
        yield FakeLink
