from dev_team import github_tools, skill_tools


def test_github_adapter_rejects_unsafe_inputs():
    result = github_tools.github_repo_info("owner/../repo")
    assert result["status"] == "error"
    result = github_tools.github_list_pull_requests(state="invalid")
    assert result["status"] == "error"


def test_github_adapter_is_explicit_when_cli_is_missing(monkeypatch):
    monkeypatch.setattr(github_tools.shutil, "which", lambda _: None)
    result = github_tools.github_repo_info("owner/repo")
    assert result["status"] == "error"
    assert "not installed" in result["summary"]


def test_skill_catalog_loads_existing_skill():
    result = skill_tools.list_skills()
    assert result["status"] == "success"
    assert any(item["name"] == "testing" for item in result["artifacts"][0])
    loaded = skill_tools.load_skill("testing")
    assert loaded["status"] == "success"
    assert "# Testing" in loaded["artifacts"][0]["content"]
