# Live call test

Run these steps yourself to test the phone agent on real calls. Each step says what success looks like.

> **Calls are real and billed.** Use numbers you own, for example a second Vobiz number on your account, and stop the tunnel when you are done.

## 0. Prepare

```bash
cd Vobiz-LangChain-Agent
uv sync
cp .env.example .env
```

In `.env`, set:

- `VOBIZ_AUTH_ID` and `VOBIZ_AUTH_TOKEN`.
- A working model key. OpenAI is the default (`OPENAI_API_KEY`). To use another provider, change `VOBIZ_AGENT_MODEL` and set its key:
  - `anthropic:claude-sonnet-5-5`: run `uv sync --extra anthropic`, then set `ANTHROPIC_API_KEY`.
  - `google_genai:gemini-3.8-flash`: run `uv sync --extra google`, then set `GOOGLE_API_KEY`.

Check the agent first, in the terminal:

```bash
uv run vobiz-agent --once "What is my Vobiz account balance?"
```

Success: a line `[tools: get_account_balance]` followed by `agent> ...` with your balance.

## 1. Start a tunnel (terminal 1)

```bash
cloudflared tunnel --url http://localhost:8000
```

Copy the `https://<random>.trycloudflare.com` URL it prints. Below it is called `PUBLIC_URL`.

## 2. Start the phone agent (terminal 2)

```bash
export PUBLIC_URL=https://<random>.trycloudflare.com
uv run vobiz-phone-agent
```

Success:

```text
INFO vobiz.phone: answer URL for your Vobiz application: https://<random>.trycloudflare.com/voice/answer
INFO vobiz.phone: phone agent ready: openai:gpt-6.2-sol, 13 tools: ['get_account_balance', ...]
INFO:     Uvicorn running on http://127.0.0.1:8000
```

Check it through the tunnel (terminal 3):

```bash
curl -s "$PUBLIC_URL/healthz"
curl -s -X POST "$PUBLIC_URL/voice/answer" -d 'CallUUID=curl-test&From=%2B10000000000&To=%2B10000000001'
```

Success: `{"ok":true,...}`, then VobizXML that starts with `<Response><Gather action="https://<random>.trycloudflare.com/voice/turn" ...>`.

## 3. Inbound call

1. In the [Vobiz console](https://console.vobiz.ai), open **Applications** and create an application (or edit a test one). Write down its current URLs so you can restore them later.
2. Set **Answer URL** to `PUBLIC_URL/voice/answer` and **Hangup URL** to `PUBLIC_URL/voice/hangup`, both with method **POST**.
3. Open **Phone Numbers** and attach one of your Vobiz numbers to this application.
4. Call that number from your phone. When the greeting plays, ask "What is my Vobiz account balance?", then say "goodbye".

Success in terminal 2:

```text
INFO vobiz.phone: webhook signature: valid            (or: absent (accepted: verify_if_present))
INFO vobiz.phone: call <CallUUID> answered (inbound, from +<your phone> to +<your Vobiz number>)
INFO vobiz.phone: call <CallUUID> caller: What is my Vobiz account balance?
INFO vobiz.phone: call <CallUUID> agent [tools: get_account_balance]: Your available balance is ...
INFO vobiz.phone: call <CallUUID> caller: goodbye
INFO vobiz.phone: call <CallUUID> ended (NORMAL_CLEARING)
```

## 4. Outbound call

Keep terminals 1 and 2 running. Replace `FROM_NUMBER` with a Vobiz number on your account and `TO_NUMBER` with your own phone, both in E.164 (`+919876543210`):

```bash
export PUBLIC_URL=https://<random>.trycloudflare.com
VOBIZ_ENABLE_CALLS=true \
VOBIZ_ALLOWED_DESTINATIONS=TO_NUMBER \
VOBIZ_MAX_CALLS_PER_HOUR=3 \
uv run vobiz-phone-call --from FROM_NUMBER --to TO_NUMBER
```

Type `yes` when asked. Success:

```text
{
  "ok": true,
  "request_uuid": "...",
  ...
}
{
  "ok": true,
  "state": "live",
  "call_status": "ringing"
}
```

Your phone rings. When you answer, you hear the greeting, and terminal 2 shows the same log lines as above with `(outbound, ...)`.

## 5. Turn on strict signatures (optional)

If step 3 or 4 logged `webhook signature: valid`, restart the phone agent with:

```bash
VOBIZ_PHONE_WEBHOOK_SIGNATURE=require uv run vobiz-phone-agent
```

Then repeat one call. If it logged `absent`, Vobiz is not signing these URLs. Keep `verify_if_present`, or configure credentials on the callback URLs as described in [Validating callbacks](https://www.vobiz.ai/docs/concepts/validating-callbacks).

## 6. Clean up

- Restore the application's original answer and hangup URLs, or detach your number from the test application.
- Stop the tunnel (Ctrl+C in terminal 1) and the phone agent (Ctrl+C in terminal 2).

## If something goes wrong

| What you see | What to check |
|---|---|
| The call drops right after it connects | The answer URL and method in the application, and that the tunnel is still up (`curl "$PUBLIC_URL/healthz"`). |
| Terminal 2 shows nothing during the call | The application points at an old tunnel URL. Tunnel URLs change on each `cloudflared` run. |
| `403` and `bad or replayed signature` | `PUBLIC_URL` must match the host in the application exactly. |
| "Sorry, something went wrong" on the call | The model call failed. Terminal 2 shows the error, usually the provider key. |
| `make_call` returns `"ok": false` | Read `error` and `message`. Common causes: `VOBIZ_ALLOWED_DESTINATIONS` does not include `TO_NUMBER`, or `FROM_NUMBER` is not a Vobiz number on your account. |
| Need the hangup cause | Ask the terminal agent: `uv run vobiz-agent --once "Show my last call record and its hangup cause"`. |
