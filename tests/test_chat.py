import pytest

from dev_team import chat_service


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
