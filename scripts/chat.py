"""Interactive in-memory customer-service conversation."""

import argparse
from datetime import date

from emporio.adapters.inbound.conversation import Conversation
from emporio.adapters.outbound.gemini import GeminiUnavailable
from emporio.application.orders import CustomerContext
from emporio.bootstrap import (
    build_application,
    build_gemini_service,
    build_policy_search,
    load_settings,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Chat local do Empório da Música fictício.")
    parser.add_argument(
        "--demo-date", action="store_true", help="Usar a data sintética 2026-12-01."
    )
    parser.add_argument("--show-tools", action="store_true", help="Mostrar ferramentas executadas.")
    options = parser.parse_args()
    settings = load_settings()
    application = (
        build_application(settings, today=lambda: date(2026, 12, 1))
        if options.demo_date
        else build_application(settings)
    )
    try:
        policies = build_policy_search(settings)
        # Interactive CLI is anonymous. No free-text input is trusted as a verified identity.
        service = build_gemini_service(application, policies, CustomerContext(), settings)
        conversation = Conversation(service)
        print("Empório da Música (demonstração). Digite 'sair' para encerrar.")
        while True:
            try:
                question = input("Você: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if question.lower() in {"sair", "exit", "quit"}:
                break
            if not question:
                continue
            try:
                answer = conversation.ask(question)
                if options.show_tools:
                    for call in answer.tool_executions:
                        print(f"[ferramenta: {call.name}]")
                print(f"Assistente: {answer.text}")
            except (GeminiUnavailable, ValueError) as error:
                print(f"Assistente: Não foi possível responder: {error}")
    finally:
        application.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
