"""Place one outbound call that connects the called person to the phone agent.

    uv run vobiz-phone-call --from FROM_NUMBER --to TO_NUMBER

It calls the Vobiz MCP Server's make_call tool directly (no LLM involved) with
answer_url=<PUBLIC_URL>/voice/answer. The call is real and billed, so it asks before dialling.
Needs VOBIZ_ENABLE_CALLS=true; the MCP server's guardrails (VOBIZ_ALLOWED_DESTINATIONS, ...) still apply.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import uuid
from dataclasses import replace
from urllib.parse import urlsplit

from dotenv import load_dotenv

from .agent import open_vobiz_tools
from .config import ConfigError, Settings, load_settings

E164 = re.compile(r"^\+[1-9]\d{6,14}$")


def call_settings(settings: Settings, public_url: str) -> Settings:
    """Settings for the MCP server used to place the call: make_call visible, our host allowed."""
    host = urlsplit(public_url).hostname or ""
    env = dict(settings.server_env)
    hosts = [h.strip() for h in env.get("VOBIZ_ALLOWED_URL_HOSTS", "").split(",") if h.strip()]
    if host and host not in hosts:
        hosts.append(host)
    env["VOBIZ_ALLOWED_URL_HOSTS"] = ",".join(hosts)
    return replace(settings, transport="stdio", tools="make_call,get_call_status", server_env=env)


def make_call_args(public_url: str, from_number: str, to_number: str) -> dict:
    base = public_url.rstrip("/")
    return {
        "from": from_number,
        "to": to_number,
        "answer_url": f"{base}/voice/answer",
        "answer_method": "POST",
        "hangup_url": f"{base}/voice/hangup",
        "confirm": True,
        "idempotency_key": f"phone-agent-{uuid.uuid4()}",
    }


def _text(content) -> str:
    return content if isinstance(content, str) else "".join(b.get("text", "") for b in content)


async def run(args: argparse.Namespace) -> int:
    settings = load_settings()
    if settings.transport != "stdio":
        raise ConfigError("vobiz-phone-call starts its own MCP server: set VOBIZ_MCP_TRANSPORT=stdio")
    if os.environ.get("VOBIZ_ENABLE_CALLS", "").strip().lower() != "true":
        raise ConfigError(
            "Outbound calls are off. Set VOBIZ_ENABLE_CALLS=true (and VOBIZ_ALLOWED_DESTINATIONS)."
        )
    public_url = (os.environ.get("PUBLIC_URL") or "").strip().rstrip("/")
    if not public_url.startswith("https://"):
        raise ConfigError("Set PUBLIC_URL to the https URL of your running phone agent (vobiz-phone-agent)")
    for label, number in (("--from", args.from_number), ("--to", args.to_number)):
        if not E164.match(number):
            raise ConfigError(f"{label} must be an E.164 number such as +919876543210, got {number!r}")

    call_args = make_call_args(public_url, args.from_number, args.to_number)
    print(f"About to place a REAL, billed call from {args.from_number} to {args.to_number}.")
    print(f"The called person will talk to the agent at {call_args['answer_url']}.")
    if not args.yes and input("Type 'yes' to dial: ").strip().lower() != "yes":
        print("Cancelled.")
        return 1

    async with open_vobiz_tools(call_settings(settings, public_url)) as tools:
        by_name = {t.name: t for t in tools}
        result = json.loads(_text(await by_name["make_call"].ainvoke(call_args)))
        print(json.dumps(result, indent=2))
        call_id = result.get("request_uuid") or result.get("call_uuid")
        if not result.get("ok") or not call_id:
            return 1
        await asyncio.sleep(5)
        status = json.loads(_text(await by_name["get_call_status"].ainvoke({"call_uuid": call_id})))
        print(json.dumps({k: status.get(k) for k in ("ok", "state", "call_status")}, indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="vobiz-phone-call", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--from", dest="from_number", required=True, help="caller ID: a Vobiz number, E.164")
    parser.add_argument("--to", dest="to_number", required=True, help="number to call, E.164")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args()
    load_dotenv()
    try:
        sys.exit(asyncio.run(run(args)))
    except ConfigError as err:
        sys.exit(f"Configuration error: {err}")


if __name__ == "__main__":
    main()
