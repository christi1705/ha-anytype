"""Constants for the Anytype Bridge integration."""

from __future__ import annotations

DOMAIN = "anytype_bridge"

CONF_HOST = "host"
CONF_PORT = "port"
CONF_API_KEY = "api_key"
CONF_READ_ONLY = "read_only"
CONF_ADDON_SLUG = "addon_slug"

OPT_ALLOWED_USERS = "allowed_users"
OPT_ALLOW_SCHEMA_CHANGES = "allow_schema_changes"
OPT_ALLOW_DELETE = "allow_delete"

DEFAULT_PORT = 31012

LLM_API_ID = DOMAIN
LLM_API_NAME = "Anytype"

SEARCH_TOOL_NAME = "anytype_search_tools"
CALL_TOOL_NAME = "anytype_call_tool"
