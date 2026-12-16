"""Config flow for Anytype Bridge.

Normally the Anytype add-on hands over host, port and API key itself
(Supervisor discovery); the user only confirms. Manual entry is possible.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

try:  # Home Assistant 2026.10+ validates forms with probatio
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol  # type: ignore[no-redef]

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.hassio import HassioServiceInfo

from .client import AnytypeAuthError, AnytypeError, AnytypeMcpClient
from .const import (
    CONF_API_KEY,
    CONF_HOST,
    CONF_PORT,
    CONF_READ_ONLY,
    DEFAULT_PORT,
    DOMAIN,
    OPT_ALLOW_DELETE,
    OPT_ALLOW_SCHEMA_CHANGES,
    OPT_ALLOWED_USERS,
)

TITLE = "Anytype"


class AnytypeBridgeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Anytype Bridge."""

    VERSION = 1

    def __init__(self) -> None:
        """Start empty."""
        self._discovered: dict[str, Any] = {}

    async def _async_test(self, data: Mapping[str, Any]) -> str | None:
        """Return an error key, or None when the connection works."""
        client = AnytypeMcpClient(
            async_get_clientsession(self.hass),
            data[CONF_HOST],
            int(data[CONF_PORT]),
            data[CONF_API_KEY],
        )
        try:
            await client.initialize()
        except AnytypeAuthError:
            return "invalid_auth"
        except AnytypeError:
            return "cannot_connect"
        return None

    async def async_step_hassio(
        self, discovery_info: HassioServiceInfo
    ) -> ConfigFlowResult:
        """Handle the hand-over from the Anytype add-on."""
        config = discovery_info.config
        data = {
            CONF_HOST: config[CONF_HOST],
            CONF_PORT: int(config.get(CONF_PORT, DEFAULT_PORT)),
            CONF_API_KEY: config[CONF_API_KEY],
            CONF_READ_ONLY: bool(config.get(CONF_READ_ONLY, False)),
        }
        await self.async_set_unique_id(DOMAIN)
        # Already set up: take over a new key or address, then reload.
        self._abort_if_unique_id_configured(updates=data)
        self._discovered = data
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user confirm the discovered add-on."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if (error := await self._async_test(self._discovered)) is None:
                return self.async_create_entry(title=TITLE, data=self._discovered)
            errors["base"] = error
        return self.async_show_form(step_id="hassio_confirm", errors=errors)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manual set-up."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**user_input, CONF_READ_ONLY: False}
            if (error := await self._async_test(data)) is None:
                return self.async_create_entry(title=TITLE, data=data)
            errors["base"] = error
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Required(CONF_API_KEY): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """The API key was refused."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, CONF_API_KEY: user_input[CONF_API_KEY]}
            if (error := await self._async_test(data)) is None:
                return self.async_update_reload_and_abort(entry, data=data)
            errors["base"] = error
        schema = vol.Schema(
            {
                vol.Required(CONF_API_KEY): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                )
            }
        )
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return AnytypeBridgeOptionsFlow()


class AnytypeBridgeOptionsFlow(OptionsFlow):
    """Who may use Anytype, and which extra rights the tools get."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        users = [
            SelectOptionDict(value=user.id, label=user.name or user.id)
            for user in await self.hass.auth.async_get_users()
            if not user.system_generated and user.is_active
        ]
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    OPT_ALLOWED_USERS, default=options.get(OPT_ALLOWED_USERS, [])
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=users, multiple=True, mode=SelectSelectorMode.LIST
                    )
                ),
                vol.Optional(
                    OPT_ALLOW_SCHEMA_CHANGES,
                    default=options.get(OPT_ALLOW_SCHEMA_CHANGES, False),
                ): BooleanSelector(),
                vol.Optional(
                    OPT_ALLOW_DELETE, default=options.get(OPT_ALLOW_DELETE, False)
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
