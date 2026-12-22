"""Sign in with an email and the code Meatmeet sends to it."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ApiError, ApiRejected, login_with_code, request_code
from .const import CONF_EMAIL, CONF_REFRESH_TOKEN, CONF_SCAN_INTERVAL, DOMAIN, SCAN_INTERVAL_SECONDS


class MeatmeetConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MeatmeetOptionsFlow()

    def __init__(self) -> None:
        self._email = ""
        self._session = ""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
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
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_EMAIL, default=self._email): str}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._email = entry_data[CONF_EMAIL]
        return await self.async_step_user()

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
                return self.async_create_entry(title="Meatmeet", data=data)
        return self.async_show_form(
            step_id="code",
            data_schema=vol.Schema({vol.Required("code"): str}),
            errors=errors,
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
