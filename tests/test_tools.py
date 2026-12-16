import pytest
from conftest import make_tool

from vobiz_langchain_agent.tools import DEFAULT_TOOL_NAMES, select_tools

TOOLS = [
    make_tool("get_account_balance"),
    make_tool("list_phone_numbers"),
    make_tool("list_sub_accounts"),
    make_tool("make_call", read_only=False),
]


def names(tools):
    return [t.name for t in tools]


def test_default_subset_skips_missing_names():
    assert names(select_tools(TOOLS, "default")) == ["get_account_balance", "list_phone_numbers"]
    assert names(select_tools(TOOLS, "")) == ["get_account_balance", "list_phone_numbers"]


def test_default_subset_is_read_only():
    assert "make_call" not in DEFAULT_TOOL_NAMES
    assert len(DEFAULT_TOOL_NAMES) == len(set(DEFAULT_TOOL_NAMES))


def test_all():
    assert names(select_tools(TOOLS, "ALL")) == names(TOOLS)


def test_read_only_uses_server_hint():
    assert "make_call" not in names(select_tools(TOOLS, "read-only"))
    assert len(select_tools(TOOLS, "read-only")) == 3


def test_explicit_list():
    assert names(select_tools(TOOLS, " make_call, get_account_balance ")) == [
        "make_call",
        "get_account_balance",
    ]


def test_explicit_list_rejects_unknown():
    with pytest.raises(ValueError, match="nope"):
        select_tools(TOOLS, "get_account_balance,nope")


def test_tool_errors_are_handled():
    assert all(t.handle_tool_error is True for t in select_tools(TOOLS, "all"))
