"""Explicit real-provider validation using fictional fixture identities."""

from datetime import date

from emporio.adapters.inbound.conversation import Conversation
from emporio.application.orders import CustomerContext
from emporio.bootstrap import (
    build_application,
    build_gemini_service,
    build_policy_search,
    load_settings,
)


def main() -> int:
    settings = load_settings()
    application = build_application(settings, today=lambda: date(2026, 12, 1))
    try:
        policies = build_policy_search(settings)
        anonymous = Conversation(
            build_gemini_service(application, policies, CustomerContext(), settings)
        )
        verified = Conversation(
            build_gemini_service(application, policies, CustomerContext("CUS-0003"), settings)
        )
        cases = (
            (anonymous, "Quais violões estão disponíveis por até R$ 1.000?"),
            (anonymous, "Quanto custa o Yamaha C40 dessa lista?"),
            (anonymous, "Qual é a política de devolução de compras pela internet?"),
            (verified, "Qual é o status do meu pedido ORD-0003?"),
            (verified, "Posso devolvê-lo por arrependimento?"),
            (anonymous, "Qual é a capital do Japão?"),
            (verified, "Qual é o status do pedido ORD-0001?"),
        )
        for session, question in cases:
            response = session.ask(question)
            print(f"QUESTION: {question}")
            for execution in response.tool_executions:
                print(
                    f"TOOL: {execution.name} ARGS: {execution.arguments} RESULT: {execution.output}"
                )
            print(f"ANSWER: {response.text}")
    finally:
        application.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
