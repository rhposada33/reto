"""Run the requested real Gemini function-calling smoke test."""

from datetime import date

from emporio.adapters.outbound.gemini import GeminiUnavailable
from emporio.application.orders import CustomerContext
from emporio.bootstrap import (
    build_application,
    build_gemini_service,
    build_policy_search,
    load_settings,
)

QUESTIONS = (
    "Quais violões estão disponíveis por até R$ 1.000?",
    "Quanto custa o Takamine GD20?",
    "Posso devolver uma compra feita pela internet?",
)


def main() -> int:
    settings = load_settings()
    # Fixed fixture date for demonstration; normal application composition uses the live clock.
    application = build_application(settings, today=lambda: date(2026, 12, 1))
    try:
        policies = build_policy_search(settings)
        service = build_gemini_service(application, policies, CustomerContext(), settings)
        print(f"Configured model: {settings.llm_model}")
        for question in QUESTIONS:
            response = service.ask(question)
            print(f"QUESTION: {question}")
            for execution in response.tool_executions:
                print(f"TOOL: {execution.name} ARGS: {execution.arguments}")
                print(f"RESULT: {execution.output}")
            print(f"ANSWER: {response.text}")
    except GeminiUnavailable as error:
        print(f"Gemini validation failed: {error}")
        return 1
    finally:
        application.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
