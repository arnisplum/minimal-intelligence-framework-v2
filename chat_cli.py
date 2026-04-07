"""Simple terminal chat client for the AP backend."""

import argparse
from datetime import datetime, timezone

import httpx

API = "http://127.0.0.1:8000/process"


def main() -> None:
    parser = argparse.ArgumentParser(description="AP Personal AI — CLI chat")
    parser.add_argument("--project", default="default", help="Project name (default: default)")
    parser.add_argument("--agent", action="store_true", help="Enable Agent Mode (write/execute actions)")
    args = parser.parse_args()

    project = args.project
    agent_mode = args.agent
    session_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")

    mode_label = "Agent" if agent_mode else "Ask"
    print(f"AP Personal AI  [project: {project}  session: {session_id}  mode: {mode_label}]")
    print("Type 'exit' to quit\n")

    while True:
        try:
            user_input = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not user_input:
            continue
        if user_input.lower() == "exit":
            break

        try:
            resp = httpx.post(
                API,
                json={
                    "user_input": user_input,
                    "session_id": session_id,
                    "project": project,
                    "agent_mode": agent_mode,
                },
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()

            execution = data["execution"]
            decision = data["decision"]

            print(f"\n{execution['output']}")
            print(
                f"  [{execution['mode_used']}"
                f"{' → ' + execution['capability_used'] if execution.get('capability_used') else ''}"
                f" | confidence {decision['confidence']:.0%}]"
            )
            print()

        except httpx.ConnectError:
            print("\n  [error] Backend not reachable at", API, "\n")
        except Exception as exc:
            print(f"\n  [error] {exc}\n")


if __name__ == "__main__":
    main()
