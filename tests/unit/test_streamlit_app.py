"""Exercise Streamlit session isolation and reset without external services."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

from emporio.adapters.outbound.gemini import GeminiResponse, ToolExecution


def test_chat_reruns_reset_and_identity_isolation(monkeypatch):
    import emporio.adapters.inbound.conversation as conversation_module
    import emporio.bootstrap as bootstrap

    calls = []

    class FakeConversation:
        def __init__(self, service):
            self.identity = service
            self.history = []
            calls.append(self)

        def ask(self, question):
            self.history.append(question)
            return GeminiResponse(
                f"Resposta {len(self.history)} para {self.identity}",
                (
                    ToolExecution(
                        "search_store_policies",
                        {},
                        '{"result":[{"source_filename":"politicas.pdf","section_id":"08",'
                        '"page_start":7,"page_end":7}]}',
                    ),
                ),
            )

    monkeypatch.setattr(conversation_module, "Conversation", FakeConversation)
    monkeypatch.setattr(bootstrap, "load_settings", lambda: SimpleNamespace())
    monkeypatch.setattr(bootstrap, "build_application", lambda *a, **k: Mock())
    monkeypatch.setattr(bootstrap, "build_policy_search", lambda *a, **k: Mock())
    monkeypatch.setattr(
        bootstrap,
        "build_gemini_service",
        lambda app, policies, ctx, settings: ctx.verified_customer_id,
    )

    script = Path(__file__).resolve().parents[2] / "src/emporio/adapters/inbound/streamlit_app.py"
    app = AppTest.from_file(script).run()
    assert not app.exception
    app.chat_input[0].set_value("Olá").run()
    assert len(app.chat_message) == 2
    assert len(calls) == 1 and calls[0].history == ["Olá"]
    assert any("Ferramentas consultadas" in e.label for e in app.expander)
    assert any("Fontes de políticas" in e.label for e in app.expander)
    app.chat_input[0].set_value("Outra pergunta").run()
    assert len(calls) == 1 and len(calls[0].history) == 2

    second = AppTest.from_file(script).run()
    assert not second.chat_message and len(calls) == 2
    app.selectbox[0].select("Cliente fictício 0003 — pedido ORD-0003").run()
    assert not app.chat_message and calls[-1].identity == "CUS-0003"
    assert len(calls[-1].history) == 0 and len(second.chat_message) == 0
    app.chat_input[0].set_value("Meu pedido").run()
    app.button[0].click().run()
    assert not app.chat_message and calls[-1].identity == "CUS-0003"
