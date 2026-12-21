"""Configure or inspect the local AI model runtime without exposing API keys."""

from __future__ import annotations

import argparse
import getpass
import json

from dev_team.model_config import configure_runtime, model_status


def main() -> None:
    parser = argparse.ArgumentParser(description="Configure the local AI Dev Team model")
    parser.add_argument("command", nargs="?", choices=("status", "configure"), default="status")
    parser.add_argument("--model", help="LiteLLM model name, for example openai/gpt-4o-mini")
    parser.add_argument("--prompt-api-key", action="store_true", help="Prompt without echo; key is process-only")
    parser.add_argument("--clear-api-key", action="store_true", help="Clear a key supplied during this process")
    args = parser.parse_args()
    if args.command == "status":
        print(json.dumps(model_status(), indent=2))
        return
    secret = getpass.getpass("API key (blank to keep current key): ") if args.prompt_api_key else None
    result = configure_runtime(args.model, secret or None, clear_api_key=args.clear_api_key)
    print(json.dumps(result, indent=2))
    print("API keys are held only by this process; use the provider environment variable for persistence across restarts.")


if __name__ == "__main__":
    main()
