import pytest

from dev_team import chat_service, orchestration


def test_chat_session_persists_bounded_transcript(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_service, "CHAT_FILE", tmp_path / "chat_sessions.json")

    async def fake_invoke(_agent, prompt, _session_id):
        assert "What is next?" in prompt
        return "I will inspect the current delivery state first."

    monkeypatch.setattr(chat_service, "_invoke", fake_invoke)
    session = chat_service.new_session("development_director")
    result = chat_service.send_message(session["session_id"], "What is next?", "development_director")
    assert result["message"]["role"] == "assistant"
    saved = chat_service.session_view(session["session_id"])
    assert [message["role"] for message in saved["messages"]] == ["user", "assistant"]


def test_chat_rejects_unknown_agents():
    with pytest.raises(ValueError, match="Unknown chat agent"):
        chat_service.new_session("not_an_agent")


def test_director_chat_returns_high_level_orchestration_activity(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_service, "CHAT_FILE", tmp_path / "chat_sessions.json")
    monkeypatch.setattr(orchestration, "ORCHESTRATION_FILE", tmp_path / "orchestration.json")

    async def fake_invoke(_agent, _prompt, _session_id):
        return "Delegation complete."

    monkeypatch.setattr(chat_service, "_invoke", fake_invoke)
    session = chat_service.new_session("development_director")
    result = chat_service.send_message(session["session_id"], "Coordinate a review.", "development_director")

    assert result["status"] == "complete"
    assert [event["type"] for event in result["events"]] == ["run_started", "user_request", "run_complete"]
    assert all("reasoning" not in event["summary"].lower() for event in result["events"])
