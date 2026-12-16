"""Which Anytype MCP tools may be used through Home Assistant.

Allow-list, not deny-list: a write tool that a future Anytype version adds
stays blocked until it is listed here. Reads (the server marks every GET
operation read-only) are always allowed.

This module has no Home Assistant imports so it can be tested on its own.
"""

from __future__ import annotations

# Writes that everyday use needs: create and edit objects, collections and
# queries, restore from the bin, comment, mark a chat as read.
WRITE_TOOLS: frozenset[str] = frozenset(
    {
        "create_object",
        "patch_object",
        "restore_object",
        "create_collection",
        "create_query",
        "create_discussion",
        "read_chat",
    }
)

# Changes to the structure of a space. Off unless the option is set.
SCHEMA_TOOLS: frozenset[str] = frozenset(
    {
        "create_type",
        "update_type",
        "create_property",
        "update_property",
        "create_template",
        "create_widget",
        "update_widget",
    }
)

# Deleting. Off unless the option is set.
DELETE_TOOLS: frozenset[str] = frozenset(
    {
        "delete_object",
        "delete_property",
        "delete_type",
        "delete_widget",
        "remove_publication",
    }
)

# Never available, whatever the options say:
# - publish_object puts content on the public web,
# - upload_file makes the Anytype server fetch any URL, including addresses
#   inside the home network, and store the answer where it can be read back,
# - spaces, keys and chat messages act on other people or on access itself.
NEVER_TOOLS: frozenset[str] = frozenset(
    {
        "publish_object",
        "upload_file",
        "create_space",
        "update_space",
        "create_api_key",
        "create_auth_challenge",
        "create_chat",
        "add_chat_message",
        "edit_chat_message",
        "delete_chat_message",
        "toggle_chat_reaction",
        "publish_chat_status",
    }
)

_READ_PREFIXES: tuple[str, ...] = ("get_", "list_", "search_")
_READ_NAMES: frozenset[str] = frozenset({"validate", "auth_whoami"})


def is_read_tool(name: str, read_only_hint: bool | None) -> bool:
    """Return whether the tool only reads."""
    if name in NEVER_TOOLS:
        return False
    if read_only_hint:
        return True
    return name.startswith(_READ_PREFIXES) or name in _READ_NAMES


def is_allowed(
    name: str,
    read_only_hint: bool | None,
    *,
    read_only: bool = False,
    allow_schema_changes: bool = False,
    allow_delete: bool = False,
) -> bool:
    """Return whether the tool may be listed and called."""
    if name in NEVER_TOOLS:
        return False
    if is_read_tool(name, read_only_hint):
        return True
    if read_only:
        return False
    if name in WRITE_TOOLS:
        return True
    if allow_schema_changes and name in SCHEMA_TOOLS:
        return True
    if allow_delete and name in DELETE_TOOLS:
        return True
    return False
