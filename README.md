# AI Dev Team Command Center

AI Dev Team is a local-first AI software engineering command center. A
Development Director coordinates 19 specialist agents, routes work through a
deterministic development workflow, and gives the operator a chat-first browser
interface plus a terminal client.

The project is designed for human-supervised development work: agents can
research, inspect, implement, test, review, and report progress, but the final
workflow transition still requires explicit human approval. The dashboard does
not expose model chain-of-thought or silently claim that unverified work is
complete.

## What it provides

- **Chat-first command center** with conversation history, Markdown messages,
  code blocks, copy buttons, model settings, and a separate agent activity
  panel.
- **Autonomous director coordination** where the Development Director delegates
  specialist work, receives handoffs, and synthesizes the verified result.
- **20-agent team** consisting of one director and 19 specialized software
  engineering roles.
- **Tracked workflow** with planning, architecture, implementation, testing,
  review, security review, quality gate, and human approval stages.
- **Operational dashboard** with agent availability, active work, task queues,
  pending approvals, quality-gate status, Git status, runtime information, and
  orchestration activity.
- **Local model support** through LiteLLM. The default model is
  `ollama_chat/qwen3:1.7b`, with support for provider-backed models and
  process-only API key entry.
- **MCP integrations** for a bounded workspace filesystem and `rea-agents`
  reverse-engineering/research tools.
- **GitHub read-only tools** through the GitHub CLI (`gh`) for repository
  metadata, pull requests, CI status, and PR details.
- **Sandboxed test execution** using a disposable project copy and, on Windows,
  a Job Object with timeout, process-count, and memory limits.
- **Automated browser QA** using Playwright for desktop and mobile dashboard
  checks.

## Architecture

```mermaid
flowchart LR
    operator[Operator]
    browser["Browser Command Center<br/>dashboard.html"]
    cli["Terminal Chat<br/>chat.py / chat.ps1"]
    server["Local Dashboard Server<br/>dashboard_server.py"]
    service["Shared Chat Service<br/>dev_team/chat_service.py"]
    director["Development Director<br/>Google ADK"]
    specialists["19 Specialist Agents"]
    tools["Workflow, task, GitHub, browser,<br/>filesystem, quality, and MCP tools"]
    runtime["LiteLLM Runtime<br/>Ollama or provider API"]
    state["Ignored local state<br/>workspace/*.json and audit logs"]

    operator --> browser
    operator --> cli
    browser --> server
    server --> service
    cli --> service
    service --> director
    director --> specialists
    director --> tools
    specialists --> tools
    director --> runtime
    specialists --> runtime
    service --> state
    tools --> state
```

The frontend is intentionally dependency-free HTML, CSS, and JavaScript. There
is no frontend build step: `dashboard_server.py` serves `dashboard.html` over
loopback, while the Node toolchain is used for Playwright browser testing.

## Agent team

The team is created in `dev_team/agent.py`. The Development Director is the
root agent and delegates work to the following 19 specialists:

| Agent | Responsibility |
| --- | --- |
| `project_manager` | Break work into milestones, tasks, and acceptance criteria. |
| `software_architect` | Design maintainable architecture and technical specifications. |
| `technical_researcher` | Research technologies and compare implementation approaches. |
| `frontend_developer` | Develop frontend interfaces and client-side behavior. |
| `backend_developer` | Develop backend services and application logic. |
| `python_developer` | Write Python applications, automation, and scripts. |
| `api_engineer` | Design and implement APIs and integrations. |
| `database_engineer` | Design data models, schemas, and queries. |
| `ai_ml_engineer` | Develop AI integrations, agents, and ML components. |
| `security_engineer` | Identify security issues and recommend secure implementations. |
| `devops_engineer` | Design CI/CD pipelines and development automation. |
| `cloud_engineer` | Design cloud infrastructure and hosting solutions. |
| `systems_engineer` | Configure development environments and operating systems. |
| `qa_engineer` | Develop quality assurance strategies and test plans. |
| `automated_testing_engineer` | Write and run unit, integration, and automated tests. |
| `code_reviewer` | Review code quality, correctness, and maintainability. |
| `debugging_specialist` | Diagnose software failures and propose fixes. |
| `ui_ux_designer` | Design accessible and intuitive user experiences. |
| `technical_writer` | Create technical documentation and developer guides. |

The Director is instructed to use specialist handoffs for planning,
architecture, implementation, testing, review, security, research, and
operations work. The dashboard activity stream records high-level events such
as delegation, tool calls, tool results, errors, and completion status. It does
not persist private model reasoning.

## Workflow and approval boundary

Tracked work follows the ordered state machine in `dev_team/workflow.py`:

```text
planning
  -> architecture
  -> implementation
  -> testing
  -> review
  -> security_review
  -> quality_gate
  -> human_approval
  -> completed
```

Important behavior:

1. A task cannot skip workflow stages.
2. Failed stages move the task to `blocked` rather than retrying forever.
3. Test recovery is bounded and creates a debugging task when appropriate.
4. The final transition to `completed` requires explicit operator approval.
5. Dashboard mutation endpoints require the local operator confirmation header.
6. GitHub integrations are read-only; the application does not push, merge, or
   release through its agent tools.

## Requirements

- Windows PowerShell is the primary supported shell because the launch scripts
  are PowerShell scripts.
- Python 3.10 or newer.
- Node.js 20 or newer for the Playwright toolchain and `npx`-based MCP servers.
- Git.
- Ollama if you want to use the default local model.
- GitHub CLI (`gh`) only if you want the optional GitHub read-only tools.
- Network access the first time `npx` resolves the MCP packages, and whenever a
  hosted model provider is used.

## Installation

### 1. Clone the repository

```powershell
git clone https://github.com/unusually-anxious/AI-Dev-Team.git
Set-Location AI-Dev-Team
```

### 2. Create and activate the Python environment

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install "google-adk==2.17.1" "litellm==1.114.2" "mcp==2.4.0" "pytest==9.2.0"
```

If PowerShell blocks local scripts for the current session, run this once in
that PowerShell window and then activate the environment again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Create the ignored runtime-state directory on a fresh clone:

```powershell
New-Item -ItemType Directory -Force workspace | Out-Null
```

### 3. Install the Node and Playwright tools

```powershell
npm ci
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.playwright-browsers"
npx playwright install chromium
```

The dashboard itself does not require a JavaScript build. `npm ci` installs
Playwright for browser smoke tests and responsive dashboard QA.

### 4. Optional: prepare Ollama

The default runtime is `ollama_chat/qwen3:1.7b`. Install Ollama, then pull the
model:

```powershell
ollama pull qwen3:1.7b
ollama list
```

Keep Ollama running while you use the agents. On Windows, the Ollama desktop
application normally keeps the local service available. If the service is not
running, start it with:

```powershell
ollama serve
```

No API key is required for the default local model.

### 5. Optional: authenticate GitHub CLI

GitHub tools are optional and read-only. Install the GitHub CLI, then run:

```powershell
gh auth login
gh auth status
```

The GitHub adapter uses the authenticated `gh` executable for repository
metadata, pull requests, CI runs, and pull-request detail. It does not expose
push, merge, issue mutation, or release actions to agents.

## Running the application

### Browser command center

Launch the browser dashboard and open it automatically:

```powershell
.\dashboard.ps1 -Browser
```

Launch it without opening a browser:

```powershell
.\dashboard.ps1 -Browser -NoOpen
```

The default address is:

```text
http://127.0.0.1:8765/
```

Use a different port if another local process is using `8765`:

```powershell
.\dashboard.ps1 -Browser -Port 8766
```

The script prints the server PID. Stop that process when finished:

```powershell
Stop-Process -Id <server-pid>
```

The dashboard opens on the Development Director chat by default. Use the left
navigation to move between chat, the command center, tasks, agent directory,
and settings. The activity panel keeps technical orchestration events separate
from the operator-facing conversation.

### Terminal dashboard

For a compact read-only system summary:

```powershell
.\dashboard.ps1
```

It reports agent inventory, active tasks, approvals, blocked work, Git status,
quality status, and model state.

### Terminal chat client

Start a new chat with the Development Director:

```powershell
.\chat.ps1
```

Select a specialist explicitly:

```powershell
.\chat.ps1 -Agent software_architect
```

Resume a known session:

```powershell
.\chat.ps1 -Session chat-<session-id>
```

The Python entry point is also available directly:

```powershell
.\.venv\Scripts\python.exe chat.py --agent development_director
```

Inside the terminal chat, use `/new` to start a new session and `/exit` or
`/quit` to leave.

## Model configuration and API keys

The model runtime is managed by `dev_team/model_config.py` and uses LiteLLM
model identifiers. The dashboard's Settings panel and `model.py` expose safe
runtime status without returning secret values.

Inspect the current runtime:

```powershell
.\.venv\Scripts\python.exe model.py status
```

Select a model and persist its non-secret model metadata:

```powershell
.\.venv\Scripts\python.exe model.py configure --model ollama_chat/qwen3:1.7b
```

For a hosted provider, set the provider key in the process environment before
launching the dashboard. Example:

```powershell
$env:OPENAI_API_KEY = "<your-key>"
$env:AI_DEV_MODEL = "openai/<model-id>"
.\dashboard.ps1 -Browser
```

Other provider environment variables recognized by the runtime include
`OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`,
`GROQ_API_KEY`, `MISTRAL_API_KEY`, `DEEPSEEK_API_KEY`, `XAI_API_KEY`,
`TOGETHERAI_API_KEY`, and `AZURE_API_KEY`. `AI_DEV_API_KEY` is the generic
fallback for providers without a dedicated variable.

The dashboard can accept a key through its local Settings panel, but that key
is held only in the current dashboard server process. API keys are not written
to `workspace/model_config.json`, chat transcripts, audit records, or API
responses. For persistence across restarts, use the provider environment
variable before starting the process. Never commit a real key to the
repository.

## MCP integrations

MCP server processes are configured in `dev_team/agent.py`:

- `@modelcontextprotocol/server-filesystem` is scoped to the ignored
  `workspace` directory and provides bounded file operations to the Python
  developer.
- `rea-agents@6.7.0 mcp` is exposed with the `rea_` tool prefix to the
  Development Director and selected research, security, debugging, systems,
  and code-review specialists.

The project starts these servers with `npx -y` when an agent needs them, so a
separate global installation is not required. Node.js and network access must
be available the first time they are resolved. MCP calls are subject to the
agent tool configuration and, for the REA toolset, explicit confirmation is
required by the tool wrapper.

## Dashboard API

The local server exposes these routes:

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/` or `/dashboard.html` | Serve the browser command center. |
| `GET` | `/api/state` | Return tasks, agents, Git, quality, model, pipeline, and orchestration state. |
| `GET` | `/api/chat?session_id=...` | Read one bounded chat session. |
| `GET` | `/api/sessions` | List compact conversation history for the sidebar. |
| `POST` | `/api/chat` | Send a message to the selected agent. |
| `POST` | `/api/model` | Change the current model or set/clear a process-only API key. |
| `POST` | `/api/tasks/{task_id}/{action}` | Apply an allowed workflow action. |

All POST requests require:

```text
X-Local-Operator: AI-DEV-LOCAL
```

Example chat request:

```powershell
$headers = @{ "X-Local-Operator" = "AI-DEV-LOCAL" }
$body = @{
    session_id = "chat-dashboard"
    agent = "development_director"
    message = "Inspect the current test failures and coordinate a safe fix."
} | ConvertTo-Json

Invoke-RestMethod `
    -Uri "http://127.0.0.1:8765/api/chat" `
    -Method Post `
    -Headers $headers `
    -ContentType "application/json" `
    -Body $body
```

The server binds to loopback by default and only accepts `127.0.0.1` or
`localhost`. This is a local operator boundary, not an internet-facing
authentication system. Do not expose the server directly to an untrusted
network.

## Persistent local state

Runtime state is intentionally ignored by Git and created under `workspace/`:

| File | Purpose |
| --- | --- |
| `tasks.json` | Tasks, statuses, assignments, workflow metadata, and transitions. |
| `project_context.json` | Bounded requirements, architecture decisions, known issues, history, and test results. |
| `chat_sessions.json` | Bounded chat transcripts used by the CLI and dashboard. |
| `orchestration.json` | High-level director/specialist activity for the activity panel. |
| `audit_log.jsonl` | Redacted operational audit events. |
| `model_config.json` | Non-secret selected-model metadata. |
| `quality_report.json` | Latest automated quality-gate report. |
| `browser-artifacts/` | Playwright screenshots and browser QA evidence. |

The application uses bounded records and temporary-file replacement for most
state writes. Delete local state only when you intentionally want to reset the
local project history.

## Testing and quality checks

Run the Python test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider workspace tests
```

Run Python compilation checks:

```powershell
.\.venv\Scripts\python.exe -m compileall -q dev_team dashboard_server.py chat.py model.py tests
```

Start the dashboard first, then run the desktop/mobile Playwright QA suite:

```powershell
.\dashboard.ps1 -Browser -NoOpen
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.playwright-browsers"
$env:BASE_URL = "http://127.0.0.1:8765/"
npm run test:dashboard
```

The dashboard QA suite verifies the chat-first landing view, responsive mobile
navigation, command-center view, API availability, mutation guards, and browser
console/network errors. Screenshots and evidence are written under the ignored
`workspace/browser-artifacts/` directory.

Run the automated quality gate:

```powershell
.\.venv\Scripts\python.exe quality_gate.py
```

The quality gate runs tests in a disposable workspace copy. On Windows, the
test process is also attached to a Job Object with a 90-second timeout, a
512 MB process-memory limit, a 32-process limit, and kill-on-close behavior.
The report is written to `workspace/quality_report.json`.

## Troubleshooting

### `ModuleNotFoundError` or the wrong Python interpreter

Activate the virtual environment and invoke its interpreter explicitly:

```powershell
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider workspace tests
```

### Ollama connection or model errors

Confirm that Ollama is running and that the model exists:

```powershell
ollama list
ollama run qwen3:1.7b
```

If you selected a hosted provider, confirm both `AI_DEV_MODEL` and that
provider's API key environment variable are set in the same PowerShell session
that launches the dashboard.

### `gh` is not recognized

GitHub access is optional. Install the GitHub CLI, restart PowerShell so PATH is
refreshed, then run `gh auth login`. The rest of the dashboard and local agent
workflow can run without it.

### MCP startup fails

Check that Node.js 20 or newer is on PATH and that `npx` can reach the npm
registry. The filesystem and REA MCP packages are resolved on demand. A first
agent request can take longer while the packages are downloaded.

### Port `8765` is already in use

Use another loopback port:

```powershell
.\dashboard.ps1 -Browser -Port 8766
```

Then set `BASE_URL` to the matching port when running browser QA.

### Playwright cannot find Chromium

Install the browser into the project's ignored browser directory:

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.playwright-browsers"
npx playwright install chromium
```

## Repository map

| Path | Purpose |
| --- | --- |
| `dashboard.html` | Chat-first browser command center UI. |
| `dashboard_server.py` | Loopback HTTP server and dashboard API routes. |
| `dashboard.ps1` | Terminal dashboard and browser-server launcher. |
| `chat.py` / `chat.ps1` | Terminal chat client. |
| `model.py` | Model status and runtime configuration CLI. |
| `dev_team/agent.py` | Director, specialist roster, ADK wiring, and MCP toolsets. |
| `dev_team/chat_service.py` | Shared chat/session boundary for dashboard and CLI. |
| `dev_team/workflow.py` | Ordered workflow state machine and approval transition. |
| `dev_team/sandbox_runner.py` | Disposable, resource-bounded test runner. |
| `dev_team/*_tools.py` | Task, Git, GitHub, quality, browser, context, and security adapters. |
| `scripts/dashboard-qa.cjs` | Playwright dashboard contract and responsive QA. |
| `tests/` | Python unit and integration tests. |
| `ARCHITECTURE.md` | Detailed architectural and security notes. |

## Security notes

This project is intended for local, human-supervised development. The built-in
process sandbox improves safety for test execution but is not a full VM,
container, or network-isolated environment. Do not run untrusted code with
access to sensitive host credentials. Keep API keys in environment variables or
the current process, never in source files or ignored state that could later be
shared accidentally.

The repository currently does not declare an open-source license. Add a license
before redistributing the project.
