import json

import pytest

from app.ai.ai_assistant import SYSTEM_PROMPT, AIRuleAssistant
from app.ai.groq_client import AIError, GroqClient
from app.ai.response_parser import RuleParseError, extract_json_text, parse_rule_response

GOOD = {"name": "PDFs", "description": "Move PDFs", "trigger": "new_file",
        "conditions": [{"field": "extension", "value": ".pdf"}],
        "action": {"type": "move", "destination": "Documents/PDFs"}}


def test_parse_plain_json():
    spec = parse_rule_response(json.dumps(GOOD))
    assert spec.action.destination == "Documents/PDFs" and spec.conditions[0].value == [".pdf"]


def test_parse_fenced_and_chatty():
    text = "Sure! Here is your rule:\n```json\n" + json.dumps(GOOD) + "\n```\nHope it helps"
    assert parse_rule_response(text).name == "PDFs"
    assert parse_rule_response("blah " + json.dumps(GOOD) + " trailing").name == "PDFs"


def test_parse_reference_style_flat_rule():
    flat = {"trigger": "new_file", "condition": {"extension": ".pdf"}, "action": "move", "destination": "Documents"}
    spec = parse_rule_response(json.dumps(flat), default_name="Move PDFs")
    assert spec.name == "Move PDFs" and spec.action.type == "move" and spec.action.destination == "Documents"
    assert spec.conditions[0].field == "extension"


@pytest.mark.parametrize("text", [
    "", "   ", "no json here", "{not json}", "[1, 2, 3]", '{"name": "x"', "null",
    json.dumps({**GOOD, "action": {"type": "delete", "destination": "x"}}),
    json.dumps({**GOOD, "action": {"type": "move"}}),
    json.dumps({**GOOD, "trigger": "on_full_moon"}),
    json.dumps({**GOOD, "conditions": [{"field": "extension"}]}),
    json.dumps({**GOOD, "action": {"type": "move", "destination": "../../Windows"}}),
])
def test_invalid_ai_responses_are_rejected(text):
    with pytest.raises(RuleParseError):
        parse_rule_response(text)


@pytest.mark.parametrize("payload", [
    {**GOOD, "command": "rm -rf /"},
    {**GOOD, "action": {"type": "move", "destination": "x", "shell": "calc.exe"}},
    {**GOOD, "conditions": [{"field": "extension", "value": ".pdf", "script": "import os"}]},
])
def test_executable_content_is_refused(payload):
    with pytest.raises(RuleParseError) as exc:
        parse_rule_response(json.dumps(payload))
    assert "executable" in str(exc.value)


def test_extract_json_handles_braces_in_strings():
    assert json.loads(extract_json_text('x {"a": "}{", "b": 1} y')) == {"a": "}{", "b": 1}


# ---- client with a fake SDK ------------------------------------------------
class FakeSDK:
    def __init__(self, reply=None, error=None, models=("llama-3.3-70b-versatile",)):
        self.reply, self.error, self.calls = reply, error, []
        sdk = self

        class Completions:
            def create(self, **kw):
                sdk.calls.append(kw)
                if sdk.error:
                    raise sdk.error
                msg = type("M", (), {"content": sdk.reply})
                return type("R", (), {"choices": [type("C", (), {"message": msg})]})

        class Models:
            def list(self):
                if sdk.error:
                    raise sdk.error
                return type("L", (), {"data": [type("Mo", (), {"id": m}) for m in models]})

        self.chat = type("Chat", (), {"completions": Completions()})
        self.models = Models()


def client_with(sdk, key="gsk_test"):
    return GroqClient(lambda: key, model="test-model", sdk_factory=lambda k, t: sdk)


def test_assistant_end_to_end_with_fake_sdk():
    sdk = FakeSDK(reply=json.dumps(GOOD))
    sug = AIRuleAssistant(client_with(sdk)).suggest_rule("Move all PDF files from Downloads to Documents/PDFs")
    assert sug.spec.name == "PDFs"
    call = sdk.calls[0]
    assert call["model"] == "test-model"
    assert call["messages"][0]["content"] == SYSTEM_PROMPT
    assert call["messages"][1]["content"].startswith("Move all PDF")  # only the request text is sent
    assert len(call["messages"]) == 2


def test_missing_key_gives_clear_message():
    with pytest.raises(AIError, match="API key"):
        AIRuleAssistant(client_with(FakeSDK(), key=None)).suggest_rule("do something")


def test_empty_and_overlong_requests():
    a = AIRuleAssistant(client_with(FakeSDK(reply="{}")))
    with pytest.raises(AIError):
        a.suggest_rule("   ")
    with pytest.raises(AIError):
        a.suggest_rule("x" * 5000)


def test_invalid_model_answer_becomes_ai_error():
    with pytest.raises(AIError, match="could not be used"):
        AIRuleAssistant(client_with(FakeSDK(reply="Sorry, I cannot do that"))).suggest_rule("hi")
    with pytest.raises(AIError):
        AIRuleAssistant(client_with(FakeSDK(reply=""))).suggest_rule("hi")


def _status_error(cls_name, status):
    import groq
    import httpx
    req = httpx.Request("POST", "https://api.groq.com/x")
    resp = httpx.Response(status, request=req)
    return getattr(groq, cls_name)("boom", response=resp, body=None)


@pytest.mark.parametrize("make_err,fragment", [
    (lambda: __import__("groq").APIConnectionError(request=__import__("httpx").Request("POST", "https://x")), "internet"),
    (lambda: __import__("groq").APITimeoutError(request=__import__("httpx").Request("POST", "https://x")), "in time"),
    (lambda: _status_error("AuthenticationError", 401), "rejected the API key"),
    (lambda: _status_error("RateLimitError", 429), "rate limit"),
    (lambda: _status_error("NotFoundError", 404), "model was not found"),
    (lambda: _status_error("InternalServerError", 500), "problems"),
])
def test_api_errors_are_translated(make_err, fragment):
    with pytest.raises(AIError) as exc:
        client_with(FakeSDK(error=make_err())).chat("s", "u")
    assert fragment.lower() in str(exc.value).lower()


def test_json_mode_fallback_when_unsupported():
    class Sdk(FakeSDK):
        pass
    sdk = Sdk(reply=json.dumps(GOOD))
    original = sdk.chat.completions.create
    n = {"i": 0}

    def create(**kw):
        n["i"] += 1
        if "response_format" in kw:
            err = _status_error("BadRequestError", 400)
            err.args = ("response_format is not supported",)
            raise type("BadRequestError", (Exception,), {})("response_format not supported")
        return original(**kw)

    sdk.chat.completions.create = create
    assert client_with(sdk).chat("s", "u")
    assert n["i"] == 2


def test_connection_test_lists_models_or_explains_failure():
    assert client_with(FakeSDK(models=("b", "a"))).test_connection() == ["a", "b"]
    with pytest.raises(AIError, match="rejected"):
        client_with(FakeSDK(error=_status_error("AuthenticationError", 401))).test_connection()
    with pytest.raises(AIError, match="API key"):
        client_with(FakeSDK(), key="").test_connection()
