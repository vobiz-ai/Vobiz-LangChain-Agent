from __future__ import annotations

from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.tools import StructuredTool


class ScriptedChatModel(GenericFakeChatModel):
    """Replays fixed AIMessages and accepts bind_tools, so create_agent can drive it offline."""

    def bind_tools(self, tools: Any, **kwargs: Any) -> ScriptedChatModel:
        return self


def make_tool(name: str, read_only: bool = True, result: str = '{"ok": true}') -> StructuredTool:
    async def _run(**kwargs: Any) -> str:
        return result

    return StructuredTool.from_function(
        coroutine=_run,
        name=name,
        description=f"fake {name}",
        args_schema={"type": "object", "properties": {}},
        metadata={"readOnlyHint": read_only},
    )
