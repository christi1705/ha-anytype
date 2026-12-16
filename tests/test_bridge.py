"""Tests for policy, MCP client and LLM API (run against Home Assistant 2026.12)."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import sys
from pathlib import Path
from typing import Any

from aiohttp import web
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.anytype_bridge import policy  # noqa: E402
from custom_components.anytype_bridge.client import (  # noqa: E402
    AnytypeAuthError,
    AnytypeError,
    AnytypeMcpClient,
    parse_body,
)

API_KEY = "secret-key"

# Every operation of the Anytype v2 API (anytype-heart), as served by /mcp/full
# minus the tools the server itself excludes.
OPS = {
    "list_schemas": True, "get_op_schema": True, "get_schema": True,
    "search_global": True, "list_spaces": True, "create_space": False,
    "get_space": True, "update_space": False, "list_chats": True,
    "create_chat": False, "get_chat_messages": True, "add_chat_message": False,
    "delete_chat_message": False, "edit_chat_message": False,
    "toggle_chat_reaction": False, "read_chat": False,
    "create_collection": False, "get_collection_objects": True,
    "get_collection_views": True, "upload_file": False, "list_members": True,
    "get_member_me": True, "list_objects": True, "create_object": False,
    "delete_object": False, "get_object": True, "patch_object": False,
    "create_discussion": False, "publish_object": False, "restore_object": False,
    "list_properties": True, "create_property": False, "delete_property": False,
    "update_property": False, "list_property_options": True,
    "list_publications": True, "remove_publication": False, "create_query": False,
    "get_query_objects": True, "get_query_views": True, "search_space": True,
    "get_sync_status": True, "list_templates": True, "create_template": False,
    "list_types": True, "create_type": False, "delete_type": False,
    "get_type": True, "update_type": False, "list_widgets": True,
    "create_widget": False, "delete_widget": False, "update_widget": False,
    "validate": True,
}


# --- policy -------------------------------------------------------------------


def test_policy_defaults() -> None:
    allowed = {n for n, ro in OPS.items() if policy.is_allowed(n, ro)}
    assert {"search_global", "get_object", "create_object", "patch_object"} <= allowed
    for name in ("delete_object", "publish_object", "upload_file", "create_space",
                 "update_type", "add_chat_message", "delete_type"):
        assert name not in allowed, name
    # every write that is allowed is on the explicit list
    assert {n for n in allowed if not OPS[n]} == set(policy.WRITE_TOOLS)


def test_policy_options() -> None:
    assert policy.is_allowed("update_type", False, allow_schema_changes=True)
    assert policy.is_allowed("delete_object", False, allow_delete=True)
    # never, whatever the options
    for name in policy.NEVER_TOOLS:
        assert not policy.is_allowed(name, True, allow_schema_changes=True, allow_delete=True)
    # read-only key: no writes at all
    assert not policy.is_allowed("create_object", False, read_only=True)
    assert policy.is_allowed("get_object", True, read_only=True)
    # unknown future write tools stay blocked
    assert not policy.is_allowed("archive_everything", False, allow_delete=True)
    # an explicit "writes" from the server beats a name that looks like a read
    assert not policy.is_allowed("get_object", False)
    assert not policy.is_allowed("list_new_thing", False, read_only=True)
    # without a hint, only known reads count; a read-looking name is not enough
    assert policy.is_allowed("get_object", None)
    assert not policy.is_allowed("get_secret_keys", None)
    # comments are never available
    assert not policy.is_allowed("create_discussion", False, allow_schema_changes=True, allow_delete=True)


def test_every_op_is_classified() -> None:
    known = policy.WRITE_TOOLS | policy.SCHEMA_TOOLS | policy.DELETE_TOOLS | policy.NEVER_TOOLS
    unclassified = {n for n, ro in OPS.items() if not ro and n not in known}
    assert not unclassified


# --- fake Anytype server ---------------------------------------------------------


@dataclass
class FakeAnytype:
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    sse: bool = False

    async def handle(self, request: web.Request) -> web.StreamResponse:
        if request.headers.get("Authorization") != f"Bearer {API_KEY}":
            return web.json_response({"error": "unauthorized"}, status=401)
        assert request.headers["MCP-Protocol-Version"] == "2025-06-18"
        msg = await request.json()
        method = msg["method"]
        if method == "initialize":
            result: Any = {"protocolVersion": "2025-06-18", "instructions": "Use search first."}
        elif method == "tools/list":
            names = sorted(OPS)
            half = len(names) // 2
            first = not (msg.get("params") or {}).get("cursor")
            page = names[:half] if first else names[half:]
            result = {
                "tools": [
                    {
                        "name": n,
                        "description": f"{n.replace('_', ' ')}.\nMore text.",
                        "inputSchema": {"type": "object", "properties": {"space_id": {"type": "string"}}},
                        "annotations": {"readOnlyHint": True} if OPS[n] else {},
                    }
                    for n in page
                ]
            }
            if first:
                result["nextCursor"] = "page2"
        elif method == "tools/call":
            params = msg["params"]
            self.calls.append((params["name"], params["arguments"]))
            result = {"content": [{"type": "text", "text": json.dumps(params)}]}
        else:
            return web.json_response({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "nope"}})
        body = {"jsonrpc": "2.0", "id": msg["id"], "result": result}
        if self.sse:
            return web.Response(text=f"event: message\ndata: {json.dumps(body)}\n\n", content_type="text/event-stream")
        return web.json_response(body)


# --- client -----------------------------------------------------------------------


def test_parse_sse() -> None:
    text = 'event: message\ndata: {"jsonrpc":"2.0","id":7,"result":{"ok":true}}\n\n'
    assert parse_body("text/event-stream", text, 7)["result"] == {"ok": True}


@pytest.mark.asyncio
@pytest.mark.parametrize("sse", [False, True])
async def test_client(aiohttp_server_factory, sse: bool) -> None:
    import aiohttp

    fake, port = await aiohttp_server_factory(FakeAnytype(sse=sse))
    async with aiohttp.ClientSession() as session:
        client = AnytypeMcpClient(session, "127.0.0.1", port, API_KEY)
        assert await client.initialize() == "Use search first."
        tools = await client.list_tools()
        assert len(tools) == len(OPS)  # both pages
        result = await client.call_tool("get_object", {"space_id": "s"})
        assert json.loads(result["content"][0]["text"])["name"] == "get_object"

        bad = AnytypeMcpClient(session, "127.0.0.1", port, "wrong")
        with pytest.raises(AnytypeAuthError):
            await bad.initialize()

        # nothing but a plain host is accepted (no user info, paths or fragments)
        for host in ("evil.com@127.0.0.1", "127.0.0.1/x", "a#b", "", "-x"):
            with pytest.raises(AnytypeError):
                AnytypeMcpClient(session, host, port, API_KEY)
        with pytest.raises(AnytypeError):
            AnytypeMcpClient(session, "127.0.0.1", 70000, API_KEY)


# --- LLM API against the real Home Assistant llm helper ---------------------------


@dataclass
class FakeUser:
    id: str
    is_admin: bool
    is_active: bool = True


class FakeAuth:
    def __init__(self, users: dict[str, FakeUser]) -> None:
        self.users = users

    async def async_get_user(self, user_id: str):
        return self.users.get(user_id)


@dataclass
class FakeEntry:
    data: dict[str, Any]
    options: dict[str, Any]


@pytest.mark.asyncio
async def test_llm_api(aiohttp_server_factory, tmp_path) -> None:
    import aiohttp
    from homeassistant.components.mcp_server.server import _format_tool
    from homeassistant.core import Context, HomeAssistant
    from homeassistant.helpers import llm

    from custom_components.anytype_bridge.llm_api import AnytypeAccess, AnytypeLlmApi

    fake, port = await aiohttp_server_factory()
    hass = HomeAssistant(str(tmp_path))
    hass.auth = FakeAuth({"admin": FakeUser("admin", True), "kid": FakeUser("kid", False)})  # type: ignore[assignment]

    async with aiohttp.ClientSession() as session:
        client = AnytypeMcpClient(session, "127.0.0.1", port, API_KEY)
        await client.initialize()
        entry = FakeEntry(data={"read_only": False}, options={})
        access = AnytypeAccess(hass, entry, client)  # type: ignore[arg-type]
        unregister = llm.async_register_api(
            hass, AnytypeLlmApi(hass=hass, id="anytype_bridge", name="Anytype", access=access)
        )

        def ctx(user: str | None) -> llm.LLMContext:
            return llm.LLMContext(
                platform="mcp_server", context=Context(user_id=user), language="de",
                assistant="conversation", device_id=None,
            )

        # admin sees two tools, with schemas Home Assistant's MCP server can publish
        inst = await llm.async_get_api(hass, "anytype_bridge", ctx("admin"))
        assert [t.name for t in inst.tools] == ["anytype_search_tools", "anytype_call_tool"]
        for tool in inst.tools:
            published = _format_tool(tool, inst.custom_serializer)
            assert published.input_schema["type"] == "object"
        assert "Use search first." in inst.api_prompt
        assert "Not available: deleting" in inst.api_prompt

        # search
        res = await inst.async_call_tool(llm.ToolInput("anytype_search_tools", {"query": "object"}))
        names = [t["name"] for t in res.data["tools"]]
        assert "get_object" in names and "delete_object" not in names
        res = await inst.async_call_tool(llm.ToolInput("anytype_search_tools", {"tools": ["patch_object", "delete_object"]}))
        assert res.data["tools"][0]["input_schema"]["type"] == "object"
        assert res.data["not_available"] == ["delete_object"]

        # call allowed / blocked
        res = await inst.async_call_tool(llm.ToolInput("anytype_call_tool", {"name": "create_object", "arguments": {"space_id": "s"}}))
        assert not res.error and fake.calls[-1] == ("create_object", {"space_id": "s"})
        n_calls = len(fake.calls)
        for blocked in ("delete_object", "publish_object", "upload_file", "add_chat_message"):
            res = await inst.async_call_tool(llm.ToolInput("anytype_call_tool", {"name": blocked, "arguments": {}}))
            assert res.error, blocked
        assert len(fake.calls) == n_calls  # nothing reached Anytype

        # non-admin and requests without user get nothing
        for user in ("kid", None):
            other = await llm.async_get_api(hass, "anytype_bridge", ctx(user))
            assert other.tools == []
            # the old instance re-checks the user on every call
            res = await inst.tools[1].async_call(hass, llm.ToolInput("anytype_call_tool", {"name": "get_object"}), ctx(user))
            assert res.error

        # a deactivated or deleted user loses access, even when listed
        entry.options["allowed_users"] = ["admin"]
        hass.auth.users["admin"].is_active = False
        assert not (await llm.async_get_api(hass, "anytype_bridge", ctx("admin"))).tools
        hass.auth.users["admin"].is_active = True
        entry.options["allowed_users"] = ["ghost"]
        assert not (await llm.async_get_api(hass, "anytype_bridge", ctx("ghost"))).tools
        entry.options = {}

        # explicit allow-list wins over admin status
        entry.options["allowed_users"] = ["kid"]
        assert (await llm.async_get_api(hass, "anytype_bridge", ctx("kid"))).tools
        assert not (await llm.async_get_api(hass, "anytype_bridge", ctx("admin"))).tools

        # option: deleting
        entry.options = {"allow_delete": True}
        access.invalidate()
        inst = await llm.async_get_api(hass, "anytype_bridge", ctx("admin"))
        assert "deleting" not in inst.api_prompt
        res = await inst.async_call_tool(llm.ToolInput("anytype_call_tool", {"name": "delete_object", "arguments": {}}))
        assert not res.error
        unregister()
    await hass.async_stop(force=True)
