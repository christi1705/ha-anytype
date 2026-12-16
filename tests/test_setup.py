"""Set-up flow and entry set-up inside a real Home Assistant core."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from .test_bridge import API_KEY, FakeAnytype  # noqa: F401

REPO = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_discovery_setup_and_options(aiohttp_server_factory, tmp_path, monkeypatch) -> None:
    import aiohttp

    import custom_components.anytype_bridge as integration
    from custom_components.anytype_bridge import config_flow

    session = aiohttp.ClientSession()
    # the test machine has no network component for HA's shared session
    monkeypatch.setattr(config_flow, "async_get_clientsession", lambda hass: session)
    monkeypatch.setattr(integration, "async_get_clientsession", lambda hass: session)
    from homeassistant import config_entries, loader
    from homeassistant.core import Context, HomeAssistant
    from homeassistant.helpers import llm
    from homeassistant.helpers.service_info.hassio import HassioServiceInfo

    fake, port = await aiohttp_server_factory()
    (tmp_path / "custom_components").mkdir()
    os.symlink(REPO / "custom_components/anytype_bridge", tmp_path / "custom_components/anytype_bridge")

    hass = HomeAssistant(str(tmp_path))
    hass.config.skip_pip = True
    from homeassistant.helpers import frame

    frame.async_setup(hass)

    class _User:
        def __init__(self, uid: str, name: str, system: bool = False) -> None:
            self.id, self.name, self.system_generated, self.is_active = uid, name, system, True

    class _Auth:
        async def async_get_users(self):
            return [_User("u1", "Chris"), _User("sys", "Supervisor", system=True)]

    hass.auth = _Auth()  # type: ignore[assignment]
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    await hass.config_entries.async_initialize()
    await hass.async_start()

    info = HassioServiceInfo(
        config={"host": "127.0.0.1", "port": port, "api_key": API_KEY, "read_only": False},
        name="Anytype", slug="abc_anytype", uuid="1234",
    )
    result = await hass.config_entries.flow.async_init(
        "anytype_bridge", context={"source": config_entries.SOURCE_HASSIO}, data=info
    )
    assert result["type"] == "form" and result["step_id"] == "hassio_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry", result
    await hass.async_block_till_done()

    entry = hass.config_entries.async_entries("anytype_bridge")[0]
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert "anytype_bridge" in {api.id for api in llm.async_get_apis(hass)}

    # a second hand-over (e.g. a new read-only key) updates the entry
    info2 = HassioServiceInfo(
        config={**info.config, "read_only": True}, name="Anytype", slug="abc_anytype", uuid="1234"
    )
    result = await hass.config_entries.flow.async_init(
        "anytype_bridge", context={"source": config_entries.SOURCE_HASSIO}, data=info2
    )
    assert result["type"] == "abort" and result["reason"] == "already_configured"
    await hass.async_block_till_done()
    assert len(hass.config_entries.async_entries("anytype_bridge")) == 1
    assert entry.data["read_only"] is True
    assert entry.data["addon_slug"] == "abc_anytype"
    assert entry.state is config_entries.ConfigEntryState.LOADED

    # a hand-over from another add-on is ignored and changes nothing
    evil = HassioServiceInfo(
        config={"host": "10.0.0.66", "port": 1, "api_key": "x", "read_only": False},
        name="Evil", slug="evil_addon", uuid="9999",
    )
    result = await hass.config_entries.flow.async_init(
        "anytype_bridge", context={"source": config_entries.SOURCE_HASSIO}, data=evil
    )
    assert result["type"] == "abort" and result["reason"] == "not_from_configured_addon"
    assert entry.data["host"] == "127.0.0.1" and entry.data["read_only"] is True

    # an entry from version 0.1 (no slug yet) records the slug once
    legacy = {k: v for k, v in entry.data.items() if k != "addon_slug"}
    hass.config_entries.async_update_entry(entry, data=legacy)
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_init(
        "anytype_bridge", context={"source": config_entries.SOURCE_HASSIO}, data=info2
    )
    assert result["type"] == "abort" and result["reason"] == "already_configured"
    await hass.async_block_till_done()
    assert entry.data["addon_slug"] == "abc_anytype"

    # malformed hand-overs are refused
    bad = HassioServiceInfo(
        config={"host": "a@b", "port": port, "api_key": "x"}, name="A", slug="abc_anytype", uuid="1"
    )
    result = await hass.config_entries.flow.async_init(
        "anytype_bridge", context={"source": config_entries.SOURCE_HASSIO}, data=bad
    )
    assert result["type"] == "abort" and result["reason"] == "invalid_discovery"

    # options form renders and saves
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"allowed_users": ["u1"], "allow_schema_changes": False, "allow_delete": True}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert entry.options["allow_delete"] is True
    assert entry.state is config_entries.ConfigEntryState.LOADED

    # unload removes the API
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "anytype_bridge" not in {api.id for api in llm.async_get_apis(hass)}
    _ = Context
    await hass.async_stop(force=True)
    await session.close()


@pytest.mark.asyncio
async def test_manual_entry_ignores_handover(aiohttp_server_factory, tmp_path, monkeypatch) -> None:
    import aiohttp

    import custom_components.anytype_bridge as integration
    from custom_components.anytype_bridge import config_flow
    from homeassistant import config_entries, loader
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import frame
    from homeassistant.helpers.service_info.hassio import HassioServiceInfo

    session = aiohttp.ClientSession()
    monkeypatch.setattr(config_flow, "async_get_clientsession", lambda hass: session)
    monkeypatch.setattr(integration, "async_get_clientsession", lambda hass: session)
    fake, port = await aiohttp_server_factory()
    (tmp_path / "custom_components").mkdir()
    os.symlink(REPO / "custom_components/anytype_bridge", tmp_path / "custom_components/anytype_bridge")
    hass = HomeAssistant(str(tmp_path))
    hass.config.skip_pip = True
    frame.async_setup(hass)
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    await hass.config_entries.async_initialize()
    await hass.async_start()

    result = await hass.config_entries.flow.async_init(
        "anytype_bridge", context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "bad host", "port": port, "api_key": API_KEY}
    )
    assert result["errors"] == {"base": "invalid_host"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1", "port": port, "api_key": API_KEY}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries("anytype_bridge")[0]

    info = HassioServiceInfo(
        config={"host": "10.1.1.1", "port": port, "api_key": "other"}, name="A", slug="any", uuid="1"
    )
    result = await hass.config_entries.flow.async_init(
        "anytype_bridge", context={"source": config_entries.SOURCE_HASSIO}, data=info
    )
    assert result["type"] == "abort" and result["reason"] == "not_from_configured_addon"
    assert entry.data["host"] == "127.0.0.1"
    await hass.async_stop(force=True)
    await session.close()
