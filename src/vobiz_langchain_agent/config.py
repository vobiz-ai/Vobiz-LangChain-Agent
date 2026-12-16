"""Read the agent's settings from environment variables."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

DEFAULT_MODEL = "openai:gpt-6.2-sol"
DEFAULT_MCP_VERSION = "1.4.3"
DEFAULT_TOOLS = "default"

# Read by this example only (as is VOBIZ_PHONE_*). Every other VOBIZ_* variable goes to the MCP server.
AGENT_VARS = frozenset(
    {"VOBIZ_AGENT_MODEL", "VOBIZ_AGENT_TOOLS", "VOBIZ_MCP_TRANSPORT", "VOBIZ_MCP_URL", "VOBIZ_MCP_VERSION"}
)

_VERSION_RE = re.compile(r"^(latest|\d+\.\d+\.\d+([-.][0-9A-Za-z.-]+)?)$")
_HTTP_URL_RE = re.compile(r"^https?://[^/\s]+(/[^\s]*)?/mcp/[A-Za-z0-9_-]{32,128}/?$")


class ConfigError(ValueError):
    """A setting is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    model: str = DEFAULT_MODEL
    transport: Literal["stdio", "http"] = "stdio"
    mcp_version: str = DEFAULT_MCP_VERSION
    mcp_url: str | None = None
    tools: str = DEFAULT_TOOLS
    server_env: dict[str, str] = field(default_factory=dict)

    @property
    def mcp_package(self) -> str:
        return f"@vobiz/mcp@{self.mcp_version}"


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Build Settings from `env` (defaults to os.environ). Raises ConfigError on bad input."""
    env = os.environ if env is None else env

    def get(name: str, default: str = "") -> str:
        return (env.get(name) or default).strip()

    transport = get("VOBIZ_MCP_TRANSPORT", "stdio").lower()
    if transport not in ("stdio", "http"):
        raise ConfigError(f"VOBIZ_MCP_TRANSPORT must be 'stdio' or 'http', got {transport!r}")

    version = get("VOBIZ_MCP_VERSION", DEFAULT_MCP_VERSION)
    if not _VERSION_RE.match(version):
        raise ConfigError(f"VOBIZ_MCP_VERSION must look like 1.4.3, got {version!r}")

    model = get("VOBIZ_AGENT_MODEL", DEFAULT_MODEL)
    tools = get("VOBIZ_AGENT_TOOLS", DEFAULT_TOOLS)
    server_env = {
        k: v
        for k, v in env.items()
        if k.startswith("VOBIZ_") and k not in AGENT_VARS and not k.startswith("VOBIZ_PHONE_")
    }

    mcp_url = None
    if transport == "stdio":
        missing = [n for n in ("VOBIZ_AUTH_ID", "VOBIZ_AUTH_TOKEN") if not get(n)]
        if missing:
            raise ConfigError(
                f"Set {' and '.join(missing)} (copy .env.example to .env). "
                "Your Auth ID and Auth Token are on the overview page of https://console.vobiz.ai"
            )
    else:
        mcp_url = get("VOBIZ_MCP_URL")
        if not mcp_url:
            raise ConfigError(
                "VOBIZ_MCP_TRANSPORT=http needs VOBIZ_MCP_URL, e.g. http://localhost:3000/mcp/<VOBIZ_HTTP_SECRET>"
            )
        if not _HTTP_URL_RE.match(mcp_url):
            raise ConfigError(
                "VOBIZ_MCP_URL must end in /mcp/<VOBIZ_HTTP_SECRET> (32-128 characters of A-Z a-z 0-9 _ -)"
            )

    return Settings(
        model=model,
        transport=transport,  # type: ignore[arg-type]
        mcp_version=version,
        mcp_url=mcp_url,
        tools=tools,
        server_env=server_env,
    )


def mcp_connection(settings: Settings) -> dict[str, Any]:
    """The langchain-mcp-adapters connection for the Vobiz MCP Server."""
    if settings.transport == "http":
        return {"transport": "streamable_http", "url": settings.mcp_url}
    return {
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", settings.mcp_package],
        # Merged over a minimal default environment (PATH, HOME, ...) by the MCP SDK.
        "env": dict(settings.server_env),
    }
