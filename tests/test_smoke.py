"""Live checks against your real Vobiz account. Read-only: they never call, message or buy anything.

set -a; source .env; set +a
uv run pytest -m smoke                      # MCP server + get_account_balance
VOBIZ_SMOKE_AGENT=1 uv run pytest -m smoke  # also one LLM turn (needs your model provider's key)
"""

import json
import os

import pytest

from vobiz_langchain_agent.agent import ask, build_agent, open_vobiz_tools
from vobiz_langchain_agent.config import load_settings

pytestmark = [
    pytest.mark.smoke,
    pytest.mark.skipif(
        not (os.getenv("VOBIZ_AUTH_ID") and os.getenv("VOBIZ_AUTH_TOKEN"))
        and os.getenv("VOBIZ_MCP_TRANSPORT", "stdio") == "stdio",
        reason="set VOBIZ_AUTH_ID and VOBIZ_AUTH_TOKEN to run smoke tests",
    ),
]


async def test_get_account_balance_over_mcp():
    settings = load_settings()
    async with open_vobiz_tools(settings) as tools:
        by_name = {t.name: t for t in tools}
        assert "get_account_balance" in by_name, sorted(by_name)
        content = await by_name["get_account_balance"].ainvoke({})
    text = content if isinstance(content, str) else "".join(b.get("text", "") for b in content)
    data = json.loads(text)
    assert data["ok"] is True, data
    assert data["balances"], data


@pytest.mark.skipif(
    not os.getenv("VOBIZ_SMOKE_AGENT"), reason="set VOBIZ_SMOKE_AGENT=1 to run a real LLM turn"
)
async def test_agent_answers_balance_question():
    settings = load_settings()
    async with open_vobiz_tools(settings) as tools:
        agent = build_agent(tools, settings.model)
        answer, used, _ = await ask(agent, [], "What is my Vobiz account balance?")
    assert "get_account_balance" in used
    assert answer.strip()
