from vobiz_langchain_agent.call import call_settings, make_call_args
from vobiz_langchain_agent.config import load_settings


def test_make_call_args():
    args = make_call_args("https://agent.example.com/", "+918000000000", "+919876543210")
    assert args["answer_url"] == "https://agent.example.com/voice/answer"
    assert args["hangup_url"] == "https://agent.example.com/voice/hangup"
    assert args["confirm"] is True and args["idempotency_key"].startswith("phone-agent-")
    assert args["from"] == "+918000000000" and args["to"] == "+919876543210"


def test_call_settings_allow_public_host():
    s = load_settings(
        {
            "VOBIZ_AUTH_ID": "MA_XXXXXXXX",
            "VOBIZ_AUTH_TOKEN": "YOUR_AUTH_TOKEN",
            "VOBIZ_ALLOWED_URL_HOSTS": "a.com",
        }
    )
    cs = call_settings(s, "https://agent.example.com")
    assert cs.server_env["VOBIZ_ALLOWED_URL_HOSTS"] == "a.com,agent.example.com"
    assert cs.tools == "make_call,get_call_status"
    assert (
        call_settings(cs, "https://agent.example.com").server_env["VOBIZ_ALLOWED_URL_HOSTS"].count("agent")
        == 1
    )
