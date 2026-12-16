"""Command-line chat with a LangChain agent that uses Vobiz MCP tools."""

from __future__ import annotations

import argparse
import asyncio
import sys

from dotenv import load_dotenv

from .agent import ask, build_agent, open_vobiz_tools
from .config import ConfigError, load_settings

EXIT_WORDS = {"exit", "quit", ":q"}


async def run(args: argparse.Namespace) -> int:
    settings = load_settings()
    async with open_vobiz_tools(settings) as tools:
        if args.list_tools:
            for tool in tools:
                print(tool.name)
            print(f"\n{len(tools)} tool(s) selected by VOBIZ_AGENT_TOOLS={settings.tools!r}", file=sys.stderr)
            return 0

        agent = build_agent(tools, settings.model)
        where = settings.mcp_url.rsplit("/", 1)[0] + "/<secret>" if settings.mcp_url else settings.mcp_package
        print(f"Vobiz agent ready: {settings.model}, {len(tools)} tools via {where}", file=sys.stderr)

        history: list = []
        if args.once:
            try:
                answer, used, _ = await ask(agent, history, args.once)
            except Exception as err:  # model provider or network error: show it briefly
                print(f"Error: {_short(err)}", file=sys.stderr)
                return 1
            _print_turn(answer, used)
            return 0

        print("Ask about your Vobiz account. Type 'exit' to quit.", file=sys.stderr)
        while True:
            try:
                question = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if not question:
                continue
            if question.lower() in EXIT_WORDS:
                return 0
            try:
                answer, used, history = await ask(agent, history, question)
            except Exception as err:  # keep the chat going after a provider or network error
                print(f"Error: {_short(err)}", file=sys.stderr)
                continue
            _print_turn(answer, used)


def _short(err: BaseException) -> str:
    while isinstance(err, BaseExceptionGroup) and err.exceptions:
        err = err.exceptions[0]
    return f"{type(err).__name__}: {str(err)[:300]}"


def _print_turn(answer: str, used: list[str]) -> None:
    if used:
        print(f"[tools: {', '.join(used)}]", file=sys.stderr)
    print(f"agent> {answer}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="vobiz-agent", description=__doc__)
    parser.add_argument("--once", metavar="QUESTION", help="ask one question and exit")
    parser.add_argument("--list-tools", action="store_true", help="print the tools the agent gets and exit")
    args = parser.parse_args()
    load_dotenv()
    try:
        sys.exit(asyncio.run(run(args)))
    except ConfigError as err:
        sys.exit(f"Configuration error: {err}")
    except ValueError as err:
        sys.exit(f"Error: {err}")


if __name__ == "__main__":
    main()
