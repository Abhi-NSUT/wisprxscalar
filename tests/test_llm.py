import json

import httpx
import pytest

from app import config, dialogue, nlu_llm


@pytest.fixture
def llm_on(monkeypatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://llm.test/v1")
    monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(config, "LLM_MODEL", "test-model")


def fake_reply(monkeypatch, content, status=200, calls=None):
    def _post(payload):
        if calls is not None:
            calls.append(payload)
        body = {"choices": [{"message": {"content": content}}]} if status == 200 else {"error": content}
        return httpx.Response(status, json=body, request=httpx.Request("POST", "http://llm.test/v1"))
    monkeypatch.setattr(nlu_llm, "_post", _post)


def test_disabled_without_keys():
    assert not config.llm_enabled()
    assert nlu_llm.extract("hello", {"slots": {}}, None) is None


def test_validates_and_drops_bad_values(llm_on, monkeypatch):
    fake_reply(monkeypatch, json.dumps({
        "name": "Ramesh", "age": 300, "gender": "male", "phone": "+91 98765 43210",
        "complaint": "bukhaar", "duration_days": "3", "department": "Cardiology",
        "red_flags": ["chest_pain", "made_up"], "intent": "maybe",
    }))
    out = nlu_llm.extract("...", {"slots": {}}, "name")
    assert out["slots"] == {"name": "Ramesh", "phone": "9876543210", "complaint": "bukhaar", "duration_days": 3}
    assert out["department"] is None and out["red_flags"] == ["chest_pain"] and out["intent"] is None


def test_json_wrapped_in_prose(llm_on, monkeypatch):
    fake_reply(monkeypatch, 'Sure! ```json\n{"age": 45}\n```')
    assert nlu_llm.extract("45", {"slots": {}}, "age")["slots"] == {"age": 45}


def test_http_error_falls_back(llm_on, monkeypatch):
    fake_reply(monkeypatch, "rate limited", status=429)
    assert nlu_llm.extract("45", {"slots": {}}, "age") is None


def test_retries_without_json_mode(llm_on, monkeypatch):
    calls = []
    state = {"n": 0}

    def _post(payload):
        calls.append(payload)
        state["n"] += 1
        if state["n"] == 1:
            return httpx.Response(400, text="response_format not supported",
                                  request=httpx.Request("POST", "http://llm.test"))
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"age": 30}'}}]},
                              request=httpx.Request("POST", "http://llm.test"))
    monkeypatch.setattr(nlu_llm, "_post", _post)
    assert nlu_llm.extract("30", {"slots": {}}, "age")["slots"] == {"age": 30}
    assert "response_format" not in calls[1]


def stub(result):
    return lambda text, session, expected: result


def test_dialogue_uses_llm_slots_and_question():
    session = dialogue.new_session("hi")
    llm = stub({"slots": {"name": "Kamla Devi", "age": 62, "complaint": "ghutno mein dard"}, "red_flags": [],
                "intent": None, "department": "Orthopaedics", "asks_for": "duration_days",
                "next_question": "Kamla ji, yeh dard kitne dinon se hai?"})
    resp = dialogue.turn(session, "main Kamla, baasath ki, ghutne dukhte hain", [], llm)
    assert resp["slots"]["name"] == "Kamla Devi" and resp["slots"]["age"] == 62
    assert resp["prompt"] == "Kamla ji, yeh dard kitne dinon se hai?"
    assert resp["llm"] == "on"


def test_llm_red_flag_adds_to_rules():
    session = dialogue.new_session("en")
    llm = stub({"slots": {}, "red_flags": ["poisoning"], "intent": None, "department": None,
                "asks_for": None, "next_question": None})
    resp = dialogue.turn(session, "he drank something from the farm shed", [], llm)
    assert resp["state"] == "EMERGENCY"


def test_rules_still_catch_emergency_when_llm_misses_it():
    session = dialogue.new_session("hi")
    llm = stub({"slots": {}, "red_flags": [], "intent": None, "department": None,
                "asks_for": None, "next_question": None})
    resp = dialogue.turn(session, "seene mein dard, saans nahi aa rahi", [], llm)
    assert resp["state"] == "EMERGENCY"


def test_llm_echo_during_readback_is_not_a_correction():
    session = dialogue.new_session("hi")
    for t in ["Mera naam Ramesh hai, 45 saal, 3 din se bukhaar", "aadmi", "nahi", "Rampur"]:
        resp = dialogue.turn(session, t)
    assert resp["state"] == "CONFIRMING"
    echo = stub({"slots": {"name": "Ramesh", "age": 45}, "red_flags": [], "intent": "yes",
                 "department": None, "asks_for": None, "next_question": None})
    resp = dialogue.turn(session, "haan", [], echo)
    assert resp["state"] == "DONE"


def test_llm_failure_marks_offline_and_continues():
    session = dialogue.new_session("hi")
    resp = dialogue.turn(session, "Mera naam Ramesh hai", [], stub(None))
    assert resp["llm"] == "error" and resp["slots"]["name"] == "Ramesh"
