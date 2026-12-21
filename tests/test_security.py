from dev_team.security import bounded_text, require_agent_id, workspace_path


def test_agent_ids_and_output_are_bounded():
    assert require_agent_id("python_developer") == "python_developer"
    try:
        require_agent_id("../escape")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid agent ID was accepted")
    assert "truncated" in bounded_text("x" * 20, limit=10)


def test_workspace_containment_rejects_traversal_and_windows_hazards(tmp_path):
    assert workspace_path(tmp_path, "nested/file.py") == (tmp_path / "nested/file.py").resolve()
    for candidate in ("../outside.py", "C:/outside.py", "NUL.txt", "report.txt:ads", "bad. "):
        try:
            workspace_path(tmp_path, candidate)
        except ValueError:
            continue
        raise AssertionError(f"unsafe path accepted: {candidate}")
