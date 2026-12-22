"""Config flow and setup, with the cloud mocked."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.components.diagnostics import REDACTED  # noqa: F401

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meatmeet.api import ApiRejected
from custom_components.meatmeet.const import CONF_EMAIL, CONF_REFRESH_TOKEN, DOMAIN

EMAIL = "cook@example.com"
NODE = "node1"
PROBE = "4d45a63101aabbccddee01680d1d0064580d410d450d3d0d44160100012fa0a5020000000020b98325010000000000000000000000"
IDLE = "4d45a63102aabbccddee02960b1f0064930b7a0b8f0b870b000001010000000000000000008d1faf25010000009cc61b0300000000"
PARAMS = {
    "Barbecue box": {
        "Hub battery level": "4d4586015e",
        "Firmware version": "4d4581040100021b",
        "Buzzer status": "4d45820101",
        "Temp type": "4d45830101",
        "BLE MAC": "b0b1b2b3b4b5",
        "SN": "serial123",
        "Insert probe mac": "4d45a808aabbccddee01",
        "Other frame": "4d45a808aabbccddee02ff",
        "Target temp": "4d45a908cafecafecafe1c0c",  # a probe that isn't reporting now
    },
    "Probe_1": {"Six sensor temp": PROBE},
    "Probe_2": {"Six sensor temp": IDLE},
    "Probe_3": {"Six sensor temp": ""},
    "Time": {},
}
API = "custom_components.meatmeet"


async def _start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_flow_creates_entry(hass):
    with patch(f"{API}.config_flow.request_code", AsyncMock(return_value="s")), patch(
        f"{API}.config_flow.login_with_code", AsyncMock(return_value="rt")
    ), patch(f"{API}.async_setup_entry", AsyncMock(return_value=True)):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"email": EMAIL}
        )
        assert result["step_id"] == "code"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code": "123456"}
        )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Meatmeet"
    assert result["data"] == {CONF_EMAIL: EMAIL, CONF_REFRESH_TOKEN: "rt"}


async def test_flow_unknown_email(hass):
    with patch(f"{API}.config_flow.request_code", AsyncMock(side_effect=ApiRejected(400))):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"email": EMAIL}
        )
    assert result["errors"] == {"base": "invalid_auth"}


async def test_flow_bad_code(hass):
    with patch(f"{API}.config_flow.request_code", AsyncMock(return_value="s")), patch(
        f"{API}.config_flow.login_with_code", AsyncMock(side_effect=ApiRejected(400))
    ):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"email": EMAIL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code": "000000"}
        )
    assert result["errors"] == {"base": "invalid_code"}


async def test_flow_already_configured(hass):
    MockConfigEntry(domain=DOMAIN, unique_id=EMAIL, data={}).add_to_hass(hass)
    request = AsyncMock(return_value="s")
    with patch(f"{API}.config_flow.request_code", request):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"email": EMAIL.upper()}
        )
    request.assert_not_called()  # aborts before Meatmeet emails a code
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def _setup(hass, params=PARAMS, connected=True, entry=None):
    entry = entry or MockConfigEntry(
        domain=DOMAIN, unique_id=EMAIL, data={CONF_EMAIL: EMAIL, CONF_REFRESH_TOKEN: "rt"}
    )
    entry.add_to_hass(hass)
    with patch(f"{API}.api.MeatmeetApi.refresh", AsyncMock()), patch(
        f"{API}.api.MeatmeetApi.nodes", AsyncMock(return_value=[NODE])
    ), patch(f"{API}.api.MeatmeetApi.params", AsyncMock(return_value=params)), patch(
        f"{API}.api.MeatmeetApi.connected", AsyncMock(return_value=connected)
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_setup_creates_entities(hass):
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=EMAIL, data={CONF_EMAIL: EMAIL, CONF_REFRESH_TOKEN: "rt"}
    )
    entry.add_to_hass(hass)
    # 0.3.0 entities that the switch and number replace
    ent0 = er.async_get(hass)
    ent0.async_get_or_create(
        "binary_sensor", DOMAIN, f"{NODE}_Probe_1_cooking", config_entry=entry
    )
    ent0.async_get_or_create("sensor", DOMAIN, f"{NODE}_Probe_1_target", config_entry=entry)
    with patch(f"{API}.api.MeatmeetApi.refresh", AsyncMock()), patch(
        f"{API}.api.MeatmeetApi.nodes", AsyncMock(return_value=[NODE])
    ), patch(f"{API}.api.MeatmeetApi.params", AsyncMock(return_value=PARAMS)), patch(
        f"{API}.api.MeatmeetApi.connected", AsyncMock(return_value=True)
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    ent = er.async_get(hass)
    temp = ent.async_get_entity_id("sensor", DOMAIN, f"{NODE}_Probe_1_temperature")
    assert hass.states.get(temp).state == "33.89"
    tip = ent.async_get_entity_id("sensor", DOMAIN, f"{NODE}_Probe_1_sensor_1")
    assert hass.states.get(tip).state == "34.32"
    assert hass.states.get(tip).name == "Meatmeet Probe 1 tip"
    s5 = ent.async_get_entity_id("sensor", DOMAIN, f"{NODE}_Probe_1_sensor_5")
    assert hass.states.get(s5).state == "33.89"
    assert hass.states.get(ent.async_get_entity_id("sensor", DOMAIN, f"{NODE}_battery")).state == "94"
    assert hass.states.get(
        ent.async_get_entity_id("binary_sensor", DOMAIN, f"{NODE}_connected")
    ).state == "on"
    assert hass.states.get("switch.meatmeet_probe_1_cooking").state == "on"
    assert hass.states.get("number.meatmeet_probe_1_target").state == "57.0"
    assert hass.states.get("switch.meatmeet_probe_2_cooking").state == "off"
    assert hass.states.get("number.meatmeet_probe_2_target").state == "unknown"
    assert hass.states.get("binary_sensor.meatmeet_probe_1_charging").state == "off"
    assert hass.states.get("binary_sensor.meatmeet_probe_2_charging").state == "on"
    assert hass.states.get("switch.meatmeet_buzzer").state == "on"
    assert hass.states.get("select.meatmeet_display_unit").state == "°C"
    # no remembered choice yet, so a matching target still reads as Custom
    assert hass.states.get("select.meatmeet_probe_1_preset").state == "Custom"
    assert hass.states.get("select.meatmeet_probe_2_preset").state == "Custom"
    assert hass.states.get("binary_sensor.meatmeet_probe_1_cooking") is None
    assert hass.states.get("sensor.meatmeet_probe_1_target") is None
    # Probe 3's frame is empty, so it exists but is unavailable.
    dead = ent.async_get_entity_id("sensor", DOMAIN, f"{NODE}_Probe_3_temperature")
    assert hass.states.get(dead).state == "unavailable"


class _Set:
    """Patches set_param, the post-write sleep and the refresh that follows it;
    calls are (param, frame)."""

    def __init__(self, params=PARAMS, connected=True):
        self._params, self._connected = params, connected

    def __enter__(self):
        self.mock = AsyncMock()
        self._p = [
            patch(f"{API}.api.MeatmeetApi.set_param", self.mock),
            patch(f"{API}.asyncio.sleep", AsyncMock()),
            patch(f"{API}.api.MeatmeetApi.params", AsyncMock(return_value=self._params)),
            patch(f"{API}.api.MeatmeetApi.connected", AsyncMock(return_value=self._connected)),
        ]
        for p in self._p:
            p.start()
        return self

    def __exit__(self, *a):
        for p in self._p:
            p.stop()

    @property
    def calls(self):
        return [c.args[1:] for c in self.mock.call_args_list]


async def _call(hass, domain, service, entity, **data):
    await hass.services.async_call(
        domain, service, {"entity_id": entity, **data}, blocking=True
    )


async def test_old_entities_removed(hass):
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=EMAIL, data={CONF_EMAIL: EMAIL, CONF_REFRESH_TOKEN: "rt"}
    )
    entry.add_to_hass(hass)
    ent = er.async_get(hass)
    ent.async_get_or_create("binary_sensor", DOMAIN, f"{NODE}_Probe_1_cooking", config_entry=entry)
    ent.async_get_or_create("sensor", DOMAIN, f"{NODE}_Probe_1_target", config_entry=entry)
    await _setup(hass, entry=entry)
    assert ent.async_get_entity_id("binary_sensor", DOMAIN, f"{NODE}_Probe_1_cooking") is None
    assert ent.async_get_entity_id("sensor", DOMAIN, f"{NODE}_Probe_1_target") is None
    assert ent.async_get_entity_id("switch", DOMAIN, f"{NODE}_Probe_1_cooking")


async def test_cook_start_and_guards(hass):
    # probe 1 has a target but isn't cooking; probe 2 is docked
    params = {
        **PARAMS,
        "Probe_1": {"Six sensor temp": PROBE.replace("0100012f", "0100002f", 1)},  # not cooking
    }
    await _setup(hass, params)
    with _Set(params) as w:
        await _call(hass, "switch", "turn_on", "switch.meatmeet_probe_1_cooking")
        assert w.calls[0][0] == "Buzzer status"
        assert w.calls[0][1].startswith("4d45300caabbccddee0101")
        with pytest.raises(HomeAssistantError, match="out of the base"):
            await _call(hass, "switch", "turn_on", "switch.meatmeet_probe_2_cooking")
        await _call(hass, "switch", "turn_off", "switch.meatmeet_probe_1_cooking")
        assert w.calls[-1] == ("Buzzer status", "4d453007aabbccddee0102")


async def test_cook_start_without_target(hass):
    params = {**PARAMS, "Probe_1": {"Six sensor temp": PROBE.replace("4416", "0000", 1)}}
    await _setup(hass, params)
    with _Set(params) as w, pytest.raises(HomeAssistantError, match="Set a target"):
        await _call(hass, "switch", "turn_on", "switch.meatmeet_probe_1_cooking")
    assert not w.calls


async def test_writes_refused_when_disconnected(hass):
    await _setup(hass, connected=False)
    with _Set() as w, pytest.raises(HomeAssistantError, match="offline"):
        await _call(hass, "switch", "turn_off", "switch.meatmeet_buzzer")
    assert not w.calls


async def test_target_preset_buzzer_unit(hass):
    await _setup(hass)
    with _Set() as w:
        await _call(hass, "number", "set_value", "number.meatmeet_probe_1_target", value=60)
        assert w.calls[-1] == ("Notify temp", "4d452908aabbccddee017017")
        await _call(hass, "number", "set_value", "number.meatmeet_probe_1_target", value=0)
        assert w.calls[-1] == ("Notify temp", "4d452908aabbccddee010000")
        await _call(
            hass, "select", "select_option", "select.meatmeet_probe_1_preset",
            option="Beef · medium rare · 57 °C",
        )
        assert w.calls[-1] == ("Notify temp", "4d452908aabbccddee01" + (5700).to_bytes(2, "little").hex())
        await _call(hass, "switch", "turn_off", "switch.meatmeet_buzzer")
        assert w.calls[-1] == ("Buzzer status", "4d45020100")
        await _call(hass, "select", "select_option", "select.meatmeet_display_unit", option="°F")
        assert w.calls[-1] == ("Temp type", "4d45030100")


async def test_get_history(hass):
    await _setup(hass)
    older = {"ts_data": [{"node_id": NODE, "params": [{"values": [{"ts": 1000, "val": IDLE}]}]}]}
    newer = {"ts_data": [{"node_id": NODE, "next_id": "p2", "params": [{"values": [
        {"ts": 3000, "val": PROBE}, {"ts": 2000, "val": "bad"}]}]}]}
    history = AsyncMock(side_effect=[newer, older])
    with patch(f"{API}.api.MeatmeetApi.history", history):
        result = await hass.services.async_call(
            DOMAIN, "get_history",
            {"probe": 1, "start": "1970-01-01T00:00:00+00:00", "end": "1970-01-01T01:00:00+00:00"},
            blocking=True, return_response=True,
        )
    assert history.call_args_list[1].args[-1] == "p2"
    times = [r["time"] for r in result["readings"]]
    assert times == ["1970-01-01T00:16:40+00:00", "1970-01-01T00:50:00+00:00"]
    assert result["readings"][1]["target"] == 57.0
    assert "aabbccddee" not in json.dumps(result)


async def test_diagnostics(hass):
    from custom_components.meatmeet.diagnostics import async_get_config_entry_diagnostics

    entry = await _setup(hass)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    for secret in (EMAIL, '"rt"', NODE, "aabbccddee", "b0b1b2b3b4b5", "serial123", "cafecafecafe"):
        assert secret not in text
    assert "<probe 2 mac>" in text


async def test_options_flow(hass):
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval": 20}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.options == {"scan_interval": 20}

