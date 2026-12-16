"""Choose which Vobiz MCP tools the agent sees."""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.tools import BaseTool

# A small read-only set that answers most account questions and keeps the prompt short.
DEFAULT_TOOL_NAMES: tuple[str, ...] = (
    "get_account_balance",
    "get_account_details",
    "get_concurrency",
    "list_transactions",
    "list_phone_numbers",
    "get_phone_number_details",
    "list_call_records",
    "get_call_details",
    "list_live_calls",
    "get_call_status",
    "list_applications",
    "list_sip_trunks",
    "list_recordings",
)


def select_tools(tools: Sequence[BaseTool], selection: str) -> list[BaseTool]:
    """Filter MCP tools by VOBIZ_AGENT_TOOLS.

    - ``default``: DEFAULT_TOOL_NAMES
    - ``read-only``: every tool the server marks with readOnlyHint
    - ``all``: every tool the server offers
    - ``a,b,c``: exactly these tool names
    """
    mode = selection.strip().lower() or "default"
    if mode == "all":
        chosen = list(tools)
    elif mode in ("read-only", "readonly", "read_only"):
        chosen = [t for t in tools if (t.metadata or {}).get("readOnlyHint") is True]
    else:
        wanted = DEFAULT_TOOL_NAMES if mode == "default" else _split(selection)
        by_name = {t.name: t for t in tools}
        unknown = [n for n in wanted if n not in by_name]
        if unknown and mode != "default":
            raise ValueError(
                f"Unknown Vobiz tool(s) in VOBIZ_AGENT_TOOLS: {', '.join(unknown)}. "
                "Run `uv run vobiz-agent --list-tools` to see the names."
            )
        chosen = [by_name[n] for n in wanted if n in by_name]

    for tool in chosen:
        # Turn tool errors into a message the model can read instead of ending the chat.
        tool.handle_tool_error = True
    return chosen


def _split(value: str) -> list[str]:
    return [p.strip() for p in value.split(",") if p.strip()]
