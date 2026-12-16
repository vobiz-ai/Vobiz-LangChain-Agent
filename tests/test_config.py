import pytest

from vobiz_langchain_agent.config import (
    DEFAULT_MCP_VERSION,
    DEFAULT_MODEL,
    ConfigError,
    load_settings,
    mcp_connection,
)

CREDS = {"VOBIZ_AUTH_ID": "MA_XXXXXXXX", "VOBIZ_AUTH_TOKEN": "YOUR_AUTH_TOKEN"}
SECRET = "a" * 40


def test_defaults():
    s = load_settings(CREDS)
    assert s.model == DEFAULT_MODEL
    assert s.transport == "stdio"
    assert s.tools == "default"
    assert s.mcp_package == f"@vobiz/mcp@{DEFAULT_MCP_VERSION}"


def test_stdio_requires_credentials():
    with pytest.raises(ConfigError, match="VOBIZ_AUTH_ID and VOBIZ_AUTH_TOKEN"):
        load_settings({})
    with pytest.raises(ConfigError, match="VOBIZ_AUTH_TOKEN"):
        load_settings({"VOBIZ_AUTH_ID": "MA_XXXXXXXX", "VOBIZ_AUTH_TOKEN": "  "})


def test_server_env_forwards_vobiz_vars_only():
    env = {**CREDS, "VOBIZ_ENABLE_CALLS": "true", "VOBIZ_AGENT_MODEL": "x:y", "OPENAI_API_KEY": "sk-test"}
    s = load_settings(env)
    assert s.server_env == {**CREDS, "VOBIZ_ENABLE_CALLS": "true"}
    conn = mcp_connection(s)
    assert conn["transport"] == "stdio"
    assert conn["command"] == "npx"
    assert conn["args"] == ["-y", f"@vobiz/mcp@{DEFAULT_MCP_VERSION}"]
    assert "OPENAI_API_KEY" not in conn["env"]


def test_overrides():
    s = load_settings(
        {
            **CREDS,
            "VOBIZ_AGENT_MODEL": "anthropic:claude-sonnet-5-5",
            "VOBIZ_MCP_VERSION": "1.5.0",
            "VOBIZ_AGENT_TOOLS": "all",
        }
    )
    assert s.model == "anthropic:claude-sonnet-5-5"
    assert s.mcp_package == "@vobiz/mcp@1.5.0"
    assert s.tools == "all"


@pytest.mark.parametrize("bad", ["v1", "1.4", "latest; rm -rf /"])
def test_bad_version(bad):
    with pytest.raises(ConfigError, match="VOBIZ_MCP_VERSION"):
        load_settings({**CREDS, "VOBIZ_MCP_VERSION": bad})


def test_bad_transport():
    with pytest.raises(ConfigError, match="VOBIZ_MCP_TRANSPORT"):
        load_settings({**CREDS, "VOBIZ_MCP_TRANSPORT": "sse"})


def test_http_mode():
    url = f"http://localhost:3000/mcp/{SECRET}"
    s = load_settings({"VOBIZ_MCP_TRANSPORT": "HTTP", "VOBIZ_MCP_URL": url})  # no credentials needed here
    assert s.transport == "http"
    assert mcp_connection(s) == {"transport": "streamable_http", "url": url}


@pytest.mark.parametrize(
    "url",
    ["", "http://localhost:3000/mcp", "http://localhost:3000/mcp/short", f"localhost:3000/mcp/{SECRET}"],
)
def test_http_mode_rejects_bad_url(url):
    with pytest.raises(ConfigError, match="VOBIZ_MCP_URL"):
        load_settings({"VOBIZ_MCP_TRANSPORT": "http", "VOBIZ_MCP_URL": url})
