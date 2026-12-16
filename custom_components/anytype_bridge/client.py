"""Minimal MCP client for the Anytype server's built-in HTTP MCP endpoint.

The anytype-cli serves MCP at ``/mcp/full``: Streamable HTTP, stateless,
one JSON-RPC message per POST, authenticated with the API key as bearer
token. Being stateless, it needs no session handling; ``initialize`` is
only sent to read the server's instructions.

No Home Assistant imports: this module can be tested on its own.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import re
from typing import Any

import aiohttp
from yarl import URL

PROTOCOL_VERSION = "2025-06-18"
LIST_TIMEOUT = 20
CALL_TIMEOUT = 75  # the server itself gives a call 60 s
MAX_RESPONSE_BYTES = 8 * 1024 * 1024

# A hostname or an IPv4 address: letters, digits, dots and hyphens only.
_HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")


def valid_host(host: str) -> bool:
    """Return whether host is a plain hostname or IPv4 address."""
    return bool(_HOST_RE.match(host)) and ".." not in host


def valid_port(port: int) -> bool:
    """Return whether port is a valid TCP port."""
    return 1 <= port <= 65535


class AnytypeError(Exception):
    """The Anytype server could not be reached or refused the request."""


class AnytypeAuthError(AnytypeError):
    """The API key was not accepted."""


def parse_body(content_type: str, text: str, request_id: int) -> dict[str, Any]:
    """Return the JSON-RPC response for ``request_id`` from a reply body.

    The endpoint answers with plain JSON; a Server-Sent-Events body is
    accepted too, so a later server version that streams still works.
    """
    if "text/event-stream" in content_type:
        for block in text.split("\n\n"):
            data = "\n".join(
                line[5:].lstrip()
                for line in block.splitlines()
                if line.startswith("data:")
            )
            if not data:
                continue
            message = json.loads(data)
            if isinstance(message, dict) and message.get("id") == request_id:
                return message
        raise AnytypeError("No response in the event stream")
    message = json.loads(text)
    if not isinstance(message, dict):
        raise AnytypeError("Unexpected response from the Anytype server")
    return message


class AnytypeMcpClient:
    """Talks JSON-RPC to the Anytype MCP endpoint."""

    def __init__(
        self, session: aiohttp.ClientSession, host: str, port: int, api_key: str
    ) -> None:
        """Store the connection details."""
        if not valid_host(host) or not valid_port(port):
            raise AnytypeError(f"Invalid address {host!r}:{port}")
        self._session = session
        self._url = URL.build(scheme="http", host=host, port=port, path="/mcp/full")
        self._api_key = api_key
        self._ids = itertools.count(1)
        self.instructions: str = ""

    async def _rpc(
        self, method: str, params: dict[str, Any] | None, timeout: float
    ) -> Any:
        request_id = next(self._ids)
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            payload["params"] = params
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
        }
        try:
            async with self._session.post(
                self._url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=timeout),
                allow_redirects=False,
            ) as resp:
                raw = await resp.content.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise AnytypeError("Response from Anytype is too large")
                text = raw.decode("utf-8", errors="replace")
                if resp.status in (401, 403):
                    raise AnytypeAuthError(
                        f"Anytype refused the API key (HTTP {resp.status})"
                    )
                if resp.status == 429:
                    raise AnytypeError("Anytype is busy, try again in a moment")
                if resp.status >= 300:
                    raise AnytypeError(
                        f"Anytype answered HTTP {resp.status}: {text[:300]}"
                    )
                message = parse_body(
                    resp.headers.get("Content-Type", ""), text, request_id
                )
        except (aiohttp.ClientError, TimeoutError, asyncio.TimeoutError) as err:
            raise AnytypeError(f"Cannot reach the Anytype app: {err}") from err
        except json.JSONDecodeError as err:
            raise AnytypeError("Invalid JSON from the Anytype server") from err

        if "error" in message:
            error = message["error"] or {}
            raise AnytypeError(str(error.get("message") or error))
        return message.get("result")

    async def initialize(self) -> str:
        """Check the connection and read the server's instructions."""
        result = await self._rpc(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "home-assistant-anytype-bridge", "version": "0.2.0"},
            },
            LIST_TIMEOUT,
        )
        self.instructions = str((result or {}).get("instructions") or "")
        return self.instructions

    async def list_tools(self) -> list[dict[str, Any]]:
        """Return every tool the server offers (all pages)."""
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(50):
            params = {"cursor": cursor} if cursor else {}
            result = await self._rpc("tools/list", params, LIST_TIMEOUT) or {}
            tools.extend(t for t in result.get("tools", []) if isinstance(t, dict))
            cursor = result.get("nextCursor")
            if not cursor:
                break
        return tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call one tool and return the MCP CallToolResult as a dict."""
        result = await self._rpc(
            "tools/call", {"name": name, "arguments": arguments}, CALL_TIMEOUT
        )
        return result if isinstance(result, dict) else {"content": [], "result": result}
