"""Offline tests: a mocked MCP client and a scripted chat model, no network or secrets."""

from contextlib import asynccontextmanager

from conftest import ScriptedChatModel, make_tool
from langchain_core.messages import AIMessage

from vobiz_langchain_agent import agent as agent_mod
from vobiz_langchain_agent.agent import ask, build_agent, open_vobiz_tools
from vobiz_langchain_agent.config import load_settings

CREDS = {"VOBIZ_AUTH_ID": "MA_XXXXXXXX", "VOBIZ_AUTH_TOKEN": "YOUR_AUTH_TOKEN"}
BALANCE = '{"ok": true, "balances": [{"currency": "INR", "available_balance": 1234.5}]}'


class FakeClient:
    instances: list["FakeClient"] = []

    def __init__(self, connections):
        self.connections = connections
        self.opened: list[str] = []
        FakeClient.instances.append(self)

    @asynccontextmanager
    async def session(self, name):
        self.opened.append(name)
        yield object()


async def test_open_vobiz_tools_uses_one_session_and_filters(monkeypatch):
    fake_tools = [make_tool("get_account_balance"), make_tool("make_call", read_only=False)]

    async def fake_load(session):
        return fake_tools

    monkeypatch.setattr(agent_mod, "load_mcp_tools", fake_load)
    settings = load_settings({**CREDS, "VOBIZ_ENABLE_CALLS": "false"})

    async with open_vobiz_tools(settings, client_factory=FakeClient) as tools:
        assert [t.name for t in tools] == ["get_account_balance"]

    client = FakeClient.instances[-1]
    assert client.opened == ["vobiz"]
    conn = client.connections["vobiz"]
    assert conn["args"][-1].startswith("@vobiz/mcp@")
    assert conn["env"]["VOBIZ_ENABLE_CALLS"] == "false"


async def test_agent_turn_calls_tool_and_answers():
    model = ScriptedChatModel(
        messages=iter(
            [
                AIMessage("", tool_calls=[{"name": "get_account_balance", "args": {}, "id": "call_1"}]),
                AIMessage("Your Vobiz balance is INR 1,234.50."),
            ]
        )
    )
    agent = build_agent([make_tool("get_account_balance", result=BALANCE)], model)

    answer, used, history = await ask(agent, [], "What is my Vobiz account balance?")

    assert used == ["get_account_balance"]
    assert answer == "Your Vobiz balance is INR 1,234.50."
    tool_msgs = [m for m in history if m.type == "tool"]
    assert "1234.5" in tool_msgs[0].text
    assert len(history) == 4  # human, ai(tool call), tool, ai(answer)


async def test_history_carries_over_between_turns():
    model = ScriptedChatModel(messages=iter([AIMessage("first"), AIMessage("second")]))
    agent = build_agent([], model)
    _, _, history = await ask(agent, [], "hi")
    answer, used, history = await ask(agent, history, "again")
    assert answer == "second"
    assert used == []
    assert len(history) == 4
