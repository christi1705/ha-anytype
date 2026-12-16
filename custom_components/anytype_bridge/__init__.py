"""Anytype Bridge: Anytype tools for Home Assistant's LLM and MCP surfaces."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import AnytypeAuthError, AnytypeError, AnytypeMcpClient
from .const import CONF_API_KEY, CONF_HOST, CONF_PORT
from .llm_api import AnytypeAccess, async_register

type AnytypeConfigEntry = ConfigEntry[AnytypeAccess]


async def async_setup_entry(hass: HomeAssistant, entry: AnytypeConfigEntry) -> None:
    """Connect to the Anytype add-on and register the LLM API."""
    client = AnytypeMcpClient(
        async_get_clientsession(hass),
        entry.data[CONF_HOST],
        int(entry.data[CONF_PORT]),
        entry.data[CONF_API_KEY],
    )
    try:
        await client.initialize()
    except AnytypeAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except AnytypeError as err:
        raise ConfigEntryNotReady(str(err)) from err

    access = AnytypeAccess(hass, entry, client)
    entry.runtime_data = access
    entry.async_on_unload(async_register(hass, access))
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))


async def _async_options_updated(hass: HomeAssistant, entry: AnytypeConfigEntry) -> None:
    """Apply new options at once."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: AnytypeConfigEntry) -> None:
    """Nothing to do: the unload callbacks unregister the LLM API."""
