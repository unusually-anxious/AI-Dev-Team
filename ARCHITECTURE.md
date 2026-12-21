# AI Development Team Architecture

## Current execution model

The Development Director owns a tracked task and advances it through a deterministic pipeline:

`planning -> architecture -> implementation -> testing -> review -> security_review -> quality_gate -> human_approval`

The state machine lives in `dev_team/workflow.py`. A task cannot skip stages, and only explicit human approval can move a task from `awaiting_approval` to `completed`.

## Recovery contract

`dev_team/recovery.py` runs the bounded test tool, classifies the failure, records the result, and creates a debugging task. Each task has a retry limit of 1-5 attempts. The system blocks and escalates after the limit; it does not run an invisible model retry loop.

## Persistent state

- `workspace/tasks.json` stores task state, transitions, workflow metadata, and recovery attempts.
- `workspace/project_context.json` stores bounded requirements, architecture decisions, known issues, history, and test results.
- `workspace/audit_log.jsonl` stores redacted orchestration events.

All writes use temporary-file replacement where practical, and context/audit entries are bounded.

## Security boundaries

`dev_team/security.py` validates agent identifiers, workspace-relative paths, Windows-unsafe path components, and tool output size. The approval script requires passing tests, successful Git status, explicit file selection, staged-path verification, and a literal `APPROVE` confirmation.

The current test runner copies the selected project into a disposable directory, invokes a fixed pytest command without a shell, removes credential/configuration directories from the child environment, and on Windows places the process tree in a Job Object with a 512 MB process-memory cap, 32-process cap, timeout, and kill-on-close behavior. This is OS-level process/resource isolation, not a full network-isolated VM or container; untrusted code should still run in a dedicated container or Windows Sandbox for production-grade isolation.

## External adapters

- `dev_team/github_tools.py` provides read-only `gh` queries for repository metadata, pull requests, CI runs, and PR detail. No push, merge, issue mutation, or release operation is exposed.
- `dev_team/browser_tools.py` provides an optional read-only Playwright smoke check. It does not click, submit, authenticate, or mutate a target.
- `dev_team/skill_tools.py` discovers and loads the existing `skills/*/SKILL.md` catalog on demand.

## Dashboard surface

- `dashboard.ps1` remains the compact terminal summary and launches the browser command center with `-Browser`.
- `dashboard_server.py` serves a loopback-only dashboard and exposes `/api/state` plus guarded local workflow actions. Mutating requests require the `X-Local-Operator: AI-DEV-LOCAL` confirmation header and reuse the existing workflow/task state machine.
- `dashboard.html` is a dependency-free executive-tech interface with queue, health, pipeline, approval, activity, responsive layouts, and explicit empty/permission states. It does not expose Git push, merge, or arbitrary file operations.

## Agent chat

- `dev_team/chat_service.py` is the shared chat boundary for the dashboard and CLI. It routes messages through the selected ADK agent, keeps bounded file-backed transcripts in `workspace/chat_sessions.json`, and records redacted audit events without persisting secrets in the audit log.
- `chat.py` and `chat.ps1` provide the terminal client. The dashboard uses `/api/chat` with the same session format, so a session ID can be resumed from either surface.
- Chat is local-only and mutating dashboard requests require the existing `X-Local-Operator: AI-DEV-LOCAL` header. Model/tool failures return an explicit error rather than silently falling back to another agent.

## Model runtime and API keys

- `dev_team/model_config.py` selects the LiteLLM model from `AI_DEV_MODEL`, non-secret `workspace/model_config.json` metadata, or the Ollama default `ollama_chat/qwen3:1.7b`.
- `dashboard.html` and `chat.py` accept a model change and optional provider key through local operator-controlled paths. The key is held only in the current process, is never persisted or returned by the API, and is cleared from the dashboard form after submission. For persistence across restarts, set the provider environment variable before launch, such as `OPENAI_API_KEY`.
- `dev_team/agent.py` refreshes the shared model instance after a runtime configuration change, so the Development Director and specialists use the same selected model without silently changing providers.

## Verification

The latest verification passes Python compilation, 31 pytest tests, the Playwright desktop/mobile dashboard check, secret-free model endpoint checks, Git diff validation, and the automated quality gate. The quality report is written to `workspace/quality_report.json`.
