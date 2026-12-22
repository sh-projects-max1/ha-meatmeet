"""Sign in with an email and the code Meatmeet sends to it, or pick a base found over Bluetooth."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak, async_discovered_service_info
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ApiError, ApiRejected, MeatmeetApi, login_with_code, request_code
from .const import (
    CONF_ADDRESS,
    CONF_BLE_ADDRESSES,
    CONF_EMAIL,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    DOMAIN,
    SCAN_INTERVAL_SECONDS,
)
from .frames import normalize_address

BLE_NAME_PREFIX = "ME_BOX"
BLE_TITLE = "Meatmeet (Bluetooth)"


class MeatmeetConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MeatmeetOptionsFlow()

    @classmethod
    @callback
    def async_supports_options_flow(cls, config_entry: ConfigEntry) -> bool:
        return CONF_EMAIL in config_entry.data

    def __init__(self) -> None:
        self._email = ""
        self._session = ""
        self._address = ""
        self._name = ""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["cloud", "bluetooth_pick"])

    async def async_step_cloud(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._email = user_input[CONF_EMAIL].strip()
            if self.source != "reauth":
                # before the code is emailed, not after the user has typed it in
                await self.async_set_unique_id(self._email.lower())
                self._abort_if_unique_id_configured()
            try:
                self._session = await request_code(
                    async_get_clientsession(self.hass), self._email
                )
            except ApiRejected as err:
                errors["base"] = "invalid_auth" if err.status == 400 else "unknown"
            except ApiError:
                errors["base"] = "cannot_connect"
            except (KeyError, TypeError):
                errors["base"] = "unknown"
            else:
                return await self.async_step_code()
        return self.async_show_form(
            step_id="cloud",
            data_schema=vol.Schema({vol.Required(CONF_EMAIL, default=self._email): str}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._email = entry_data[CONF_EMAIL]
        return await self.async_step_cloud()

    async def async_step_code(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                token = await login_with_code(
                    async_get_clientsession(self.hass),
                    self._email,
                    user_input["code"].strip(),
                    self._session,
                )
            except ApiRejected:
                errors["base"] = "invalid_code"
            except ApiError:
                errors["base"] = "cannot_connect"
            except (KeyError, TypeError):
                errors["base"] = "unknown"
            else:
                data = {CONF_EMAIL: self._email, CONF_REFRESH_TOKEN: token}
                if self.source == "reauth":
                    return self.async_update_reload_and_abort(
                        self._get_reauth_entry(), data_updates=data
                    )
                return await self._create_account_entry(data)
        return self.async_show_form(
            step_id="code",
            data_schema=vol.Schema({vol.Required("code"): str}),
            errors=errors,
        )

    async def _create_account_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        addresses: list[str] = []
        api = MeatmeetApi(async_get_clientsession(self.hass), data[CONF_EMAIL], data[CONF_REFRESH_TOKEN])
        try:
            await api.refresh()
            for node in await api.nodes():
                base = (await api.params(node)).get("Barbecue box", {})
                if address := normalize_address(base.get("BLE MAC")):
                    addresses.append(address)
            data = {**data, CONF_REFRESH_TOKEN: api.refresh_token}
        except (ApiError, ApiRejected, KeyError, TypeError, AttributeError):
            pass  # the entry works without it: setup finds the addresses on its first poll
        # the account entry takes over a base that was set up over Bluetooth alone
        for entry in self._async_current_entries():
            if CONF_EMAIL not in entry.data and entry.unique_id in addresses:
                await self.hass.config_entries.async_remove(entry.entry_id)
        return self.async_create_entry(
            title="Meatmeet", data={**data, CONF_BLE_ADDRESSES: sorted(addresses)}
        )

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        address = discovery_info.address.upper()
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        if any(address in e.data.get(CONF_BLE_ADDRESSES, []) for e in self._async_current_entries()):
            return self.async_abort(reason="already_configured")
        self._address = address
        self._name = discovery_info.name
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            # an account entry may have learned this address since the discovery was shown
            if any(self._address in e.data.get(CONF_BLE_ADDRESSES, []) for e in self._async_current_entries()):
                return self.async_abort(reason="already_configured")
            return self.async_create_entry(title=BLE_TITLE, data={CONF_ADDRESS: self._address})
        return self.async_show_form(
            step_id="bluetooth_confirm", description_placeholders={"name": self._name}
        )

    async def async_step_bluetooth_pick(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(self._address)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=BLE_TITLE, data={CONF_ADDRESS: self._address})
        taken = {
            a for e in self._async_current_entries() for a in e.data.get(CONF_BLE_ADDRESSES, [])
        } | {e.unique_id for e in self._async_current_entries()}
        found = {
            info.address.upper(): f"{info.name} ({info.address.upper()})"
            for info in async_discovered_service_info(self.hass, connectable=True)
            if info.name.startswith(BLE_NAME_PREFIX) and info.address.upper() not in taken
        }
        if not found:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="bluetooth_pick",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(found)}),
        )


class MeatmeetOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL_SECONDS)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                        vol.Coerce(int), vol.Range(min=5, max=60)
                    )
                }
            ),
        )
