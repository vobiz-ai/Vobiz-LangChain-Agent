# Vobiz LangChain agent

A LangChain agent that answers questions about your Vobiz account, using the Vobiz MCP Server's tools through `langchain-mcp-adapters`.

```text
you> What is my Vobiz account balance?
[tools: get_account_balance]
agent> Your Vobiz balance is INR 12,345.67 available.
```

## How it works

```mermaid
flowchart LR
    U[You, in the terminal] --> A["LangChain agent<br/>create_agent + init_chat_model"]
    A <--> M[LLM of your choice]
    A <-->|"MCP over stdio<br/>(or Streamable HTTP)"| S["Vobiz MCP Server<br/>npx -y @vobiz/mcp"]
    S -->|"Auth ID / Auth Token"| V[Vobiz API]
```

1. The app starts the Vobiz MCP Server as a child process (`npx -y @vobiz/mcp@1.4.3`) and opens one MCP session.
2. `langchain-mcp-adapters` turns the server's tools into LangChain tools. The app keeps a small read-only set by default.
3. `create_agent` (LangChain v1) runs the tool-calling loop with the model you pick in `VOBIZ_AGENT_MODEL`.
4. The MCP server calls the Vobiz API with your Auth ID and Auth Token, and enforces its own guardrails.

The code is in `src/vobiz_langchain_agent/`: `config.py` (settings), `tools.py` (tool filter), `agent.py` (MCP session and agent), `cli.py` (chat loop).

## Prerequisites

- Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).
- Node.js 22.9 or newer (for `npx -y @vobiz/mcp`).
- Your Vobiz **Auth ID** and **Auth Token**, from the overview page of the [Vobiz console](https://console.vobiz.ai).
- A key for your model provider (OpenAI by default; Anthropic and Google Gemini also work).

## Quickstart

```bash
git clone https://github.com/vobiz-ai/Vobiz-LangChain-Agent.git
cd Vobiz-LangChain-Agent
uv sync
cp .env.example .env        # then fill in VOBIZ_AUTH_ID, VOBIZ_AUTH_TOKEN and OPENAI_API_KEY
uv run vobiz-agent
```

Ask one question and exit:

```bash
uv run vobiz-agent --once "What is my Vobiz account balance?"
```

See which tools the agent gets:

```bash
uv run vobiz-agent --list-tools
```

More questions to try are in [`examples/prompts.md`](examples/prompts.md).

### Use another model

`VOBIZ_AGENT_MODEL` takes any `provider:model` string that LangChain's `init_chat_model` understands.

| Provider | Install | `VOBIZ_AGENT_MODEL` | Key |
|---|---|---|---|
| OpenAI (default) | included | `openai:gpt-6.2-sol` | `OPENAI_API_KEY` |
| Anthropic | `uv sync --extra anthropic` | `anthropic:claude-sonnet-5-5` | `ANTHROPIC_API_KEY` |
| Google Gemini | `uv sync --extra google` | `google_genai:gemini-3.8-flash` | `GOOGLE_API_KEY` |

### Choose the tools

The Vobiz MCP Server offers over 100 tools. Sending all of them to the model makes every prompt longer, so the app keeps 13 read-only tools by default: balance, account details, concurrency, transactions, phone numbers, call records, live calls, call status, applications, SIP trunks and recordings.

| `VOBIZ_AGENT_TOOLS` | What the agent gets |
|---|---|
| `default` | The 13 read-only tools above |
| `read-only` | Every tool the server marks as read-only |
| `all` | Every tool the server offers |
| `list_phone_numbers,get_number_health` | Exactly these tools (comma-separated) |

You can also trim the list on the server side with `VOBIZ_TOOLSETS`, for example `VOBIZ_TOOLSETS=account,records`. Every `VOBIZ_*` variable in your environment is passed to the MCP server.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `VOBIZ_AUTH_ID` | (required for stdio) | Your Vobiz Auth ID (`MA_…`, or `SA_…` for a sub-account) |
| `VOBIZ_AUTH_TOKEN` | (required for stdio) | Your Vobiz Auth Token |
| `VOBIZ_AGENT_MODEL` | `openai:gpt-6.2-sol` | Model for `init_chat_model` |
| `VOBIZ_AGENT_TOOLS` | `default` | Tool selection, see above |
| `VOBIZ_MCP_TRANSPORT` | `stdio` | `stdio` starts the server for you; `http` connects to a running one |
| `VOBIZ_MCP_VERSION` | `1.4.3` | Version of `@vobiz/mcp` started by `npx` |
| `VOBIZ_MCP_URL` | (none) | Streamable HTTP URL, `…/mcp/<VOBIZ_HTTP_SECRET>`, when `VOBIZ_MCP_TRANSPORT=http` |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` | (none) | Key for the model provider you use |
| `VOBIZ_ENABLE_CALLS` / `VOBIZ_ENABLE_MESSAGING` / `VOBIZ_ENABLE_PROVISIONING` | `false` | Server-side switches for actions, see below |

All server settings are listed in the [Vobiz MCP Server README](https://github.com/vobiz-ai/Vobiz-MCP-Server#configuration).

## Run against an HTTP server

On a server you may prefer one long-running MCP server that several agent processes share. The Vobiz MCP Server has a single-account Streamable HTTP mode for this. It is read-only over HTTP unless you set `VOBIZ_REMOTE_ALLOW_CALLS=true`.

```bash
# Terminal 1: the Vobiz MCP Server (keeps your Auth ID and Auth Token)
export VOBIZ_AUTH_ID=MA_XXXXXXXX VOBIZ_AUTH_TOKEN=YOUR_AUTH_TOKEN
export VOBIZ_HTTP_SECRET=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
echo "$VOBIZ_HTTP_SECRET"
npx -y @vobiz/mcp@1.4.3 http       # listens on http://127.0.0.1:3000

# Terminal 2: the agent (no Vobiz credentials needed here)
export VOBIZ_MCP_TRANSPORT=http
export VOBIZ_MCP_URL=http://localhost:3000/mcp/<the secret from terminal 1>
uv run vobiz-agent
```

The secret in the URL is the only thing protecting the endpoint: anyone with the URL can use your Vobiz account. Keep it private, and put the server behind HTTPS if it leaves your machine.

## Let the agent place calls

The agent ships read-only. Calls, messages and account changes are off in the Vobiz MCP Server until you turn them on.

> **Warning:** calls and messages are real. They ring real phones and are billed to your Vobiz account. Turn these on only with guardrails, and test with your own numbers first.

1. Turn on the action in `.env`, with guardrails:

   ```bash
   VOBIZ_ENABLE_CALLS=true
   VOBIZ_ALLOWED_DESTINATIONS=+919876543210     # exact numbers the agent may call
   VOBIZ_ALLOWED_COUNTRY_CODES=91
   VOBIZ_MAX_CALLS_PER_HOUR=10
   VOBIZ_MAX_CALL_DURATION_SEC=120
   ```

2. Give the agent the calling tools, for example:

   ```bash
   VOBIZ_AGENT_TOOLS=get_account_balance,list_phone_numbers,make_call,get_call_status,list_live_calls
   ```

3. Over HTTP, also start the server with `VOBIZ_REMOTE_ALLOW_CALLS=true`.

Messaging (`VOBIZ_ENABLE_MESSAGING`) and account changes such as numbers, trunks and applications (`VOBIZ_ENABLE_PROVISIONING`) work the same way. The server enforces its limits even if the model asks for more, and tools that act need an explicit confirmation. The agent's system prompt tells it to repeat the destination back and wait for your yes.

## Tests

```bash
uv run ruff check .
uv run pytest                 # offline: config, tool filter, mocked MCP client, scripted agent turn
```

Smoke tests talk to your real Vobiz account and only read data:

```bash
set -a; source .env; set +a
uv run pytest -m smoke                       # starts the MCP server and reads your balance
VOBIZ_SMOKE_AGENT=1 uv run pytest -m smoke   # also one real LLM turn
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Configuration error: Set VOBIZ_AUTH_ID and VOBIZ_AUTH_TOKEN` | Copy `.env.example` to `.env` and fill in both values. |
| `npx: command not found` or the server exits at once | Install Node.js 22.9 or newer, then run `npx -y @vobiz/mcp@1.4.3 --version`. |
| The first start is slow | `npx` downloads the server once; later starts use the npm cache. |
| Tool results say `"error": "auth_failed"` | Check the Auth ID and Auth Token in the [Vobiz console](https://console.vobiz.ai). A sub-account uses its own `SA_…` credentials. |
| `AuthenticationError` from OpenAI, Anthropic or Google | Your model provider key is missing or wrong. |
| `Unknown Vobiz tool(s) in VOBIZ_AGENT_TOOLS` | Run `uv run vobiz-agent --list-tools` with `VOBIZ_AGENT_TOOLS=all` to see the names. |
| The agent says calling is disabled | That is the default. See [Let the agent place calls](#let-the-agent-place-calls). |
| `VOBIZ_MCP_URL must end in /mcp/<VOBIZ_HTTP_SECRET>` | Use the full URL the HTTP server prints, with your secret at the end. |

## Links

- [Vobiz MCP Server docs](https://www.vobiz.ai/docs/resources/vobiz-mcp)
- [Vobiz MCP Server on GitHub](https://github.com/vobiz-ai/Vobiz-MCP-Server)
- [Vobiz Agent Skills](https://www.vobiz.ai/docs/resources/skills)
- [Vobiz API authentication](https://www.vobiz.ai/docs/api-reference/authentication)
- [LangChain MCP docs](https://docs.langchain.com/oss/python/langchain/mcp) and [`langchain-mcp-adapters`](https://github.com/langchain-ai/langchain-mcp-adapters)

For chat apps such as Claude or ChatGPT, use the hosted connector described in the Vobiz MCP Server docs instead.

## License

MIT. See [LICENSE](LICENSE).
