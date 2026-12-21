from .extra_tools import project_explorer, code_search, python_syntax_check
from .quality_tools import run_quality_gate
from .task_tools import create_task, update_task, list_tasks
from .git_review_tools import git_diff
from .git_tools import git_status
from .testing_tools import run_python_tests
from .workflow import start_workflow, advance_workflow, approve_workflow
from .recovery import recover_failed_tests
from .project_context import read_context, add_context
from .github_tools import github_repo_info, github_list_pull_requests, github_ci_status, github_view_pull_request
from .browser_tools import browser_smoke_test
from .skill_tools import list_skills, load_skill
from .metrics import metrics_snapshot
from google.adk.agents import Agent
from pathlib import Path
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters
import os
from .model_config import build_model, get_model_settings, runtime_revision
MODEL = build_model()
WORKSPACE = str(
    (Path(__file__).resolve().parent.parent / "workspace").resolve()
)

filesystem_mcp = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="npx.cmd",
            args=[
                "-y",
                "@modelcontextprotocol/server-filesystem",
                WORKSPACE
            ]
        ),
        timeout=30,
    ),
    tool_filter=[
        "read_file",
        "read_multiple_files",
        "list_directory",
        "directory_tree",
        "search_files",
        "get_file_info",
        "list_allowed_directories",
        "create_directory",
        "write_file",
        "edit_file",
    ],
)

rea_mcp = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="npx.cmd",
            args=["-y", "rea-agents@6.7.0", "mcp"],
            env=dict(os.environ),
            cwd=str(Path(__file__).resolve().parent.parent),
        ),
        timeout=60,
    ),
    tool_name_prefix="rea_",
    require_confirmation=True,
)

ROLES = {
    "project_manager": "Break projects into milestones, tasks, and acceptance criteria.",
    "software_architect": "Design maintainable software architecture and technical specifications.",
    "technical_researcher": "Research technologies and evaluate implementation approaches.",
    "frontend_developer": "Develop frontend interfaces using modern web technologies.",
    "backend_developer": "Develop backend services and application logic.",
    "python_developer": "Write Python applications, automation, and scripts.",
    "api_engineer": "Design and implement REST APIs and integrations.",
    "database_engineer": "Design databases, schemas, and queries.",
    "ai_ml_engineer": "Develop AI integrations, agents, and machine learning components.",
    "security_engineer": "Identify security vulnerabilities and recommend secure implementations.",
    "devops_engineer": "Design CI/CD pipelines and deployment automation.",
    "cloud_engineer": "Design cloud infrastructure and hosting solutions.",
    "systems_engineer": "Configure development environments, containers, and operating systems.",
    "qa_engineer": "Develop quality assurance strategies and test plans.",
    "automated_testing_engineer": "Write unit, integration, and automated tests.",
    "code_reviewer": "Review code quality, correctness, and maintainability.",
    "debugging_specialist": "Diagnose software errors and propose fixes.",
    "ui_ux_designer": "Design accessible and intuitive user interfaces.",
    "technical_writer": "Create technical documentation and developer guides."
}

specialists = []

for name, responsibility in ROLES.items():
    if name == 'python_developer':
        agent_tools = [filesystem_mcp]
    elif name == 'automated_testing_engineer':
        agent_tools = [run_python_tests]
    elif name == 'devops_engineer':
        agent_tools = [git_status]
    elif name == 'code_reviewer':
        agent_tools = [git_diff]
    else:
        agent_tools = []


    if name == "software_architect":
        agent_tools = agent_tools + [project_explorer]
    elif name == "debugging_specialist":
        agent_tools = agent_tools + [code_search]
    elif name == "security_engineer":
        agent_tools = agent_tools + [python_syntax_check]

    if name in {"technical_researcher", "security_engineer", "debugging_specialist", "systems_engineer", "code_reviewer"}:
        agent_tools = agent_tools + [rea_mcp]

    agent = Agent(
        tools=agent_tools,
        name=name,
        model=MODEL,
        mode="single_turn",
        description=responsibility,
        instruction=f"""
        You are the {name.replace('_', ' ').title()}.

        Your responsibility:
        {responsibility}

        Provide technically accurate, actionable results.
        Collaborate through the Development Director.
        Clearly distinguish proposed work from completed work.
        Never claim to have executed code or accessed files
        unless you actually used an appropriate tool.
        Do not deploy or modify production systems.
        """
    )

    specialists.append(agent)

root_agent = Agent(
    tools=[
        create_task,
        update_task,
        list_tasks,
        start_workflow,
        advance_workflow,
        approve_workflow,
        recover_failed_tests,
        run_quality_gate,
        read_context,
        add_context,
        github_repo_info,
        github_list_pull_requests,
        github_ci_status,
        github_view_pull_request,
        browser_smoke_test,
        list_skills,
        load_skill,
        metrics_snapshot,
        rea_mcp,
    ],
    name="development_director",
    model=MODEL,
    description="Director coordinating a 20-agent AI software development team.",
    instruction="""
    You are the Development Director of a 20-agent
    AI software engineering organization.

    You coordinate 19 specialized agents.

    Your responsibilities:

    1. Understand user requirements.
    2. Break projects into actionable tasks.
    3. Delegate tasks to appropriate specialists.
    4. Coordinate architecture and implementation.
    5. Review specialist responses.
    6. Identify dependencies and risks.
    7. Prioritize security, testing, and quality.
    8. Present clear progress reports.

    Delegate work when specialist expertise is needed.

    You are an autonomous coordinator, not a single-answer chatbot. For any
    request that requires planning, architecture, implementation, testing,
    review, security, research, or operations, transfer the work to the most
    relevant specialist sub-agent. Use more than one specialist when the work
    has independent tracks, then wait for their handoff results and synthesize
    the verified outcome for Kai. Never imitate a specialist, invent a handoff,
    or claim a task is complete without evidence from the responsible agent.
    Keep the operator-facing response concise while the activity stream records
    high-level delegation and tool status.

    Use start_workflow for every new tracked task and advance_workflow only
    after the current stage has produced verified evidence. Use
    recover_failed_tests for bounded test recovery; never retry indefinitely.
    Human approval is required before the final workflow transition.

    Never claim work was completed unless verified.

    Ask the user for approval before deployment,
    destructive operations, or major changes.

    You report directly to Kai, the project owner.
    """,
    sub_agents=specialists
)

_MODEL_NAME = get_model_settings().model
_MODEL_REVISION = runtime_revision()


def refresh_model() -> None:
    """Refresh every agent's LiteLlm model after runtime configuration changes."""
    global MODEL, _MODEL_NAME, _MODEL_REVISION
    settings = get_model_settings()
    revision = runtime_revision()
    if settings.model == _MODEL_NAME and revision == _MODEL_REVISION:
        return
    MODEL = build_model()
    root_agent.model = MODEL
    for specialist in specialists:
        specialist.model = MODEL
    _MODEL_NAME = settings.model
    _MODEL_REVISION = revision
