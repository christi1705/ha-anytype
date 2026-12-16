"""Which Anytype MCP tools may be used through Home Assistant.

Allow-list, not deny-list: a write tool that a future Anytype version adds
stays blocked until it is listed here. Reads (the server marks every GET
operation read-only) are always allowed.

This module has no Home Assistant imports so it can be tested on its own.
"""

from __future__ import annotations

# Writes that everyday use needs: create and edit objects, collections and
# queries, restore from the bin, mark a chat as read.
WRITE_TOOLS: frozenset[str] = frozenset(
    {
        "create_object",
        "patch_object",
        "restore_object",
        "create_collection",
        "create_query",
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
# - spaces, keys, chat messages and comments act on other people or on
#   access itself.
NEVER_TOOLS: frozenset[str] = frozenset(
    {
        "publish_object",
        "upload_file",
        "create_space",
        "update_space",
        "create_api_key",
        "create_auth_challenge",
        "create_chat",
        "create_discussion",
        "add_chat_message",
        "edit_chat_message",
        "delete_chat_message",
        "toggle_chat_reaction",
        "publish_chat_status",
    }
)

# Reads known from the Anytype API (v2). The server marks every read with
# readOnlyHint; this list only matters if a server sends no hint at all.
READ_TOOLS: frozenset[str] = frozenset(
    {
        "auth_whoami", "list_schemas", "get_op_schema", "get_schema",
        "search_global", "search_space", "validate", "list_spaces", "get_space",
        "list_chats", "get_chat_messages", "get_collection_objects",
        "get_collection_views", "list_members", "get_member_me", "list_objects",
        "get_object", "list_properties", "list_property_options",
        "list_publications", "get_query_objects", "get_query_views",
        "get_sync_status", "list_templates", "list_types", "get_type",
        "list_widgets",
    }
)


def is_read_tool(name: str, read_only_hint: bool | None) -> bool:
    """Return whether the tool only reads.

    The server's hint wins: a tool it marks as writing is never a read. Without
    a hint, only tools known to read count as reads; a name that merely looks
    like a read (get_..., list_...) is not enough.
    """
    if name in NEVER_TOOLS or read_only_hint is False:
        return False
    if read_only_hint:
        return True
    return name in READ_TOOLS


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
