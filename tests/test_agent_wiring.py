from dev_team.agent import rea_mcp, root_agent, specialists


def test_rea_mcp_is_available_to_director_and_investigation_specialists():
    assert rea_mcp in root_agent.tools
    names = {agent.name for agent in specialists if rea_mcp in agent.tools}
    assert names == {"technical_researcher", "security_engineer", "debugging_specialist", "systems_engineer", "code_reviewer"}
