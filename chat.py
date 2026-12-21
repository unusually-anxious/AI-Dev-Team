"""Terminal chat client for the AI development team."""

from __future__ import annotations

import argparse
import getpass

from dev_team.chat_service import DEFAULT_AGENT, available_agents, new_session, send_message
from dev_team.model_config import configure_runtime, model_status


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat with the AI development team")
    parser.add_argument("--agent", default=DEFAULT_AGENT, help="Agent name, for example technical_researcher")
    parser.add_argument("--session", dest="session_id", help="Resume an existing chat session")
    parser.add_argument("--model", help="Override the LiteLLM model for this process")
    parser.add_argument("--prompt-api-key", action="store_true", help="Prompt for a provider key without echoing it")
    args = parser.parse_args()
    if args.model or args.prompt_api_key:
        secret = getpass.getpass("API key (blank to keep current key): ") if args.prompt_api_key else None
        configure_runtime(args.model, secret or None)
    runtime = model_status()
    session_id = args.session_id or new_session(args.agent)["session_id"]
    agents = ", ".join(item["name"] for item in available_agents())
    print(f"AI Dev Team chat · {args.agent} · session {session_id}")
    print(f"Available agents: {agents}")
    print(f"Model runtime: {runtime['model']} · key {'configured' if runtime['key_configured'] else 'not configured'}")
    print("Type /exit to leave, /new to start a fresh session.\n")
    while True:
        try:
            message = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not message:
            continue
        if message.lower() in {"/exit", "/quit"}:
            break
        if message.lower() == "/new":
            session_id = new_session(args.agent)["session_id"]
            print(f"new session: {session_id}")
            continue
        try:
            result = send_message(session_id, message, args.agent)
            print(f"{args.agent}> {result['message']['content']}\n")
        except Exception as exc:
            print(f"chat error: {type(exc).__name__}: {exc}\n")


if __name__ == "__main__":
    main()
