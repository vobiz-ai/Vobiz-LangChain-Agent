"""Offline tests for the phone agent: fake Vobiz webhooks, scripted model, no network or secrets."""

import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager

import pytest
from conftest import ScriptedChatModel, make_tool
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from vobiz_langchain_agent.config import ConfigError, load_settings
from vobiz_langchain_agent.phone import (
    PhoneSettings,
    create_app,
    load_phone_settings,
    phone_tools,
    sign_v2,
    sign_v3,
    to_speech,
)

PUBLIC = "https://agent.example.com"
TOKEN = "YOUR_AUTH_TOKEN"
SETTINGS = load_settings({"VOBIZ_AUTH_ID": "MA_XXXXXXXX", "VOBIZ_AUTH_TOKEN": TOKEN})
BALANCE = '{"ok": true, "balances": [{"currency": "INR", "available_balance": 1234.5}]}'
CALL = {"CallUUID": "call-1", "From": "+919876543210", "To": "+918000000000", "Direction": "inbound"}


def tools_source(*tools):
    @asynccontextmanager
    async def source():
        yield list(tools)

    return source


def client_for(replies, phone=None, tools=None):
    phone = phone or PhoneSettings(public_url=PUBLIC, signature="off", max_turns=3)
    model = ScriptedChatModel(messages=iter(replies))
    tools = tools if tools is not None else [make_tool("get_account_balance", result=BALANCE)]
    app = create_app(SETTINGS, phone, model=model, tools_source=tools_source(*tools))
    return TestClient(app, base_url=PUBLIC)


def parse(resp):
    assert resp.headers["content-type"].startswith("application/xml")
    root = ET.fromstring(resp.text)  # raises if not well-formed
    assert root.tag == "Response"
    return root


def test_answer_greets_and_gathers_speech():
    with client_for([]) as c:
        root = parse(c.post("/voice/answer", data=CALL))
    gather = root.find("Gather")
    assert gather.attrib == {
        "action": f"{PUBLIC}/voice/turn",
        "method": "POST",
        "inputType": "speech",
        "speechEndTimeout": "auto",
        "language": "en-US",
        "executionTimeout": "10",
    }
    assert "timeout" not in gather.attrib and "finishOnKey" not in gather.attrib
    assert "Vobiz assistant" in gather.find("Speak").text
    assert root.find("Redirect").text == f"{PUBLIC}/voice/answer?noinput=1"


def test_turn_runs_agent_and_remembers_call():
    replies = [
        AIMessage("", tool_calls=[{"name": "get_account_balance", "args": {}, "id": "c1"}]),
        AIMessage("Your **balance** is 1,234 rupees."),
        AIMessage("You asked about your balance."),
    ]
    with client_for(replies) as c:
        c.post("/voice/answer", data=CALL)
        root = parse(c.post("/voice/turn", data={**CALL, "Speech": "What is my Vobiz account balance?"}))
        assert root.find("Gather/Speak").text == "Your balance is 1,234 rupees."
        state = c.app.state.memory.calls["call-1"]
        assert state.turns == 1 and len(state.history) == 4

        root = parse(c.post("/voice/turn", data={**CALL, "Speech": "What did I just ask?"}))
        assert root.find("Gather/Speak").text == "You asked about your balance."
        assert len(c.app.state.memory.calls["call-1"].history) == 6

        # A different call starts with empty memory.
        other = {**CALL, "CallUUID": "call-2"}
        c.post("/voice/answer", data=other)
        assert c.app.state.memory.calls["call-2"].history == []


def test_goodbye_hangs_up_and_clears_memory():
    with client_for([AIMessage("ok")]) as c:
        c.post("/voice/turn", data={**CALL, "Speech": "hello"})
        root = parse(c.post("/voice/turn", data={**CALL, "Speech": "Okay, thanks, goodbye"}))
        assert root.find("Hangup") is not None and root.find("Gather") is None
        assert "call-1" not in c.app.state.memory.calls


def test_max_turns_hangs_up():
    with client_for([AIMessage("one"), AIMessage("two"), AIMessage("three")]) as c:
        for _ in range(2):
            assert parse(c.post("/voice/turn", data={**CALL, "Speech": "hi"})).find("Gather") is not None
        root = parse(c.post("/voice/turn", data={**CALL, "Speech": "hi"}))
        assert root.find("Hangup") is not None
        assert root.find("Speak").text.startswith("three")


def test_empty_speech_reprompts_then_hangs_up():
    with client_for([]) as c:
        root = parse(c.post("/voice/turn", data={**CALL, "Speech": ""}))
        assert "didn't catch" in root.find("Gather/Speak").text
        root = parse(c.post("/voice/turn", data={**CALL, "Speech": ""}))
        assert root.find("Hangup") is not None


def test_noinput_redirect_and_hangup_route():
    with client_for([]) as c:
        c.post("/voice/answer", data=CALL)
        root = parse(c.post("/voice/answer?noinput=1", data=CALL))
        assert root.find("Gather") is not None
        root = parse(c.post("/voice/hangup", data={**CALL, "HangupCauseName": "NORMAL_CLEARING"}))
        assert len(root) == 0
        assert "call-1" not in c.app.state.memory.calls
        # A hangup notification posted to the answer URL is acknowledged with an empty Response.
        assert len(parse(c.post("/voice/answer", data={**CALL, "CallStatus": "completed"}))) == 0


def test_xml_escapes_model_output():
    with client_for([AIMessage('Say <Hangup/ & "quotes" & </Speak>')]) as c:
        root = parse(c.post("/voice/turn", data={**CALL, "Speech": "hi"}))
    assert root.find("Gather/Speak").text == 'Say <Hangup/ & "quotes" & </Speak'
    assert root.find("Hangup") is None


def test_agent_error_is_spoken_not_raised():
    class Boom(ScriptedChatModel):
        def _generate(self, *a, **k):
            raise RuntimeError("provider down")

    phone = PhoneSettings(public_url=PUBLIC, signature="off")
    app = create_app(SETTINGS, phone, model=Boom(messages=iter([])), tools_source=tools_source())
    with TestClient(app, base_url=PUBLIC) as c:
        root = parse(c.post("/voice/turn", data={**CALL, "Speech": "hi"}))
    assert "went wrong" in root.find("Gather/Speak").text


# ── signatures ──


def signed(path, nonce="12345678901234567890", version="v3", token=TOKEN):
    signer = sign_v3 if version == "v3" else sign_v2
    return {
        f"X-Vobiz-Signature-{version.upper()}": signer(token, PUBLIC + path, nonce),
        f"X-Vobiz-Signature-{version.upper()}-Nonce": nonce,
    }


def test_signature_require_mode():
    phone = PhoneSettings(public_url=PUBLIC, auth_token=TOKEN, signature="require")
    with client_for([], phone=phone) as c:
        assert c.post("/voice/answer", data=CALL).status_code == 403
        assert (
            c.post("/voice/answer", data=CALL, headers=signed("/voice/answer", token="wrong")).status_code
            == 403
        )
        assert c.post("/voice/answer", data=CALL, headers=signed("/voice/answer")).status_code == 200
        # Same nonce again is a replay.
        assert c.post("/voice/answer", data=CALL, headers=signed("/voice/answer")).status_code == 403
        # V2 works too; the query string is not part of the signed URL.
        headers = signed("/voice/answer", nonce="99999999999999999999", version="v2")
        assert c.post("/voice/answer?noinput=1", data=CALL, headers=headers).status_code == 200


def test_default_verify_if_present_allows_unsigned_rejects_bad():
    phone = PhoneSettings(public_url=PUBLIC, auth_token=TOKEN)
    with client_for([], phone=phone) as c:
        assert c.post("/voice/answer", data=CALL).status_code == 200
        assert (
            c.post("/voice/answer", data=CALL, headers=signed("/voice/answer", token="x")).status_code == 403
        )


# ── settings and helpers ──


def test_phone_settings():
    ps = load_phone_settings({"PUBLIC_URL": "https://abc.trycloudflare.com/", "VOBIZ_AUTH_TOKEN": TOKEN})
    assert ps.public_url == "https://abc.trycloudflare.com"
    assert ps.signature == "verify_if_present" and ps.allow_actions is False and ps.port == 8000
    with pytest.raises(ConfigError, match="PUBLIC_URL"):
        load_phone_settings({"VOBIZ_AUTH_TOKEN": TOKEN})
    with pytest.raises(ConfigError, match="VOBIZ_AUTH_TOKEN"):
        load_phone_settings({"PUBLIC_URL": PUBLIC})
    with pytest.raises(ConfigError, match="EXECUTION|GATHER_TIMEOUT"):
        load_phone_settings(
            {"PUBLIC_URL": PUBLIC, "VOBIZ_AUTH_TOKEN": TOKEN, "VOBIZ_PHONE_GATHER_TIMEOUT": "90"}
        )
    assert (
        load_phone_settings({"PUBLIC_URL": PUBLIC, "VOBIZ_PHONE_WEBHOOK_SIGNATURE": "off"}).auth_token == ""
    )


def test_phone_vars_not_forwarded_to_mcp_server():
    s = load_settings({**SETTINGS.server_env, "VOBIZ_PHONE_GREETING": "hi", "PUBLIC_URL": PUBLIC})
    assert "VOBIZ_PHONE_GREETING" not in s.server_env and "PUBLIC_URL" not in s.server_env


def test_phone_tools_read_only_by_default():
    tools = [make_tool("get_account_balance"), make_tool("make_call", read_only=False)]
    assert [t.name for t in phone_tools(tools, allow_actions=False)] == ["get_account_balance"]
    assert len(phone_tools(tools, allow_actions=True)) == 2


def test_to_speech():
    assert to_speech("**Hi** [docs](https://x.y) `code`") == "Hi docs code"
    long = "This is a sentence. " * 60
    assert len(to_speech(long)) <= 600 and to_speech(long).endswith(".")
    assert to_speech("  ") != ""
