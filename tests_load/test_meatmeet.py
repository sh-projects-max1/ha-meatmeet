"""Config flow and setup, with the cloud mocked."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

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
    "Barbecue box": {"Hub battery level": "4d4586015e", "Firmware version": "4d4581040100021b"},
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


async def test_setup_creates_entities(hass):
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=EMAIL, data={CONF_EMAIL: EMAIL, CONF_REFRESH_TOKEN: "rt"}
    )
    entry.add_to_hass(hass)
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
    assert hass.states.get("binary_sensor.meatmeet_probe_1_cooking").state == "on"
    assert hass.states.get("sensor.meatmeet_probe_1_target").state == "57.0"
    assert hass.states.get("binary_sensor.meatmeet_probe_2_cooking").state == "off"
    assert hass.states.get("sensor.meatmeet_probe_2_target").state == "unknown"
    # Probe 3's frame is empty, so it exists but is unavailable.
    dead = ent.async_get_entity_id("sensor", DOMAIN, f"{NODE}_Probe_3_temperature")
    assert hass.states.get(dead).state == "unavailable"
