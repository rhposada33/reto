"""Session-isolated Streamlit interface for the fictional store demonstration."""

import json
import logging
from datetime import date
from typing import Any

import streamlit as st

from emporio.adapters.inbound.conversation import Conversation
from emporio.application.orders import CustomerContext
from emporio.bootstrap import (
    build_application,
    build_gemini_service,
    build_policy_search,
    load_settings,
)

LOGGER = logging.getLogger(__name__)
IDENTITIES = {
    "Visitante anônimo": None,
    "Cliente fictício 0001 — pedido ORD-0001": "CUS-0001",
    "Cliente fictício 0002 — pedido ORD-0002": "CUS-0002",
    "Cliente fictício 0003 — pedido ORD-0003": "CUS-0003",
}
EXAMPLES = (
    "Quais violões estão disponíveis por até R$ 1.000?",
    "Quanto custa o Takamine GD20?",
    "Qual é o horário de funcionamento da loja?",
    "Posso devolver uma compra feita pela internet?",
    "Qual é o status do meu pedido?",
)


def policy_sources(executions: tuple[Any, ...]) -> tuple[tuple[str, str, int, int], ...]:
    """Extract only provenance returned by successful policy search calls."""
    sources: list[tuple[str, str, int, int]] = []
    for call in executions:
        if call.name != "search_store_policies":
            continue
        try:
            results = json.loads(call.output).get("result")
            if not isinstance(results, list):
                continue
            for passage in results:
                source = (
                    passage["source_filename"],
                    passage["section_id"],
                    passage["page_start"],
                    passage["page_end"],
                )
                if source not in sources:
                    sources.append(source)
        except (ValueError, TypeError, KeyError):
            LOGGER.warning("Policy tool returned invalid source metadata")
    return tuple(sources)


def reset_conversation(identity: str | None) -> None:
    """Bind a new conversation to the selected trusted demonstration context."""
    service = build_gemini_service(
        st.session_state.application,
        st.session_state.policies,
        CustomerContext(identity),
        st.session_state.settings,
    )
    st.session_state.conversation = Conversation(service)
    st.session_state.messages = []
    st.session_state.active_identity = identity


def initialize() -> None:
    """Initialize dependencies once per browser session, without global caches."""
    if "application" in st.session_state:
        return
    settings = load_settings()
    application = build_application(settings, today=lambda: date(2026, 12, 1))
    try:
        policies = build_policy_search(settings)
    except Exception:
        application.close()
        raise
    st.session_state.settings = settings
    st.session_state.application = application
    st.session_state.policies = policies


def render_message(message: dict[str, Any]) -> None:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("tools"):
            with st.expander("Ferramentas consultadas"):
                for name in message["tools"]:
                    st.write(name)
        if message.get("sources"):
            with st.expander("Fontes de políticas consultadas"):
                st.caption("Trechos recuperados como candidatos à resposta.")
                for filename, section, start, end in message["sources"]:
                    pages = str(start) if start == end else f"{start}–{end}"
                    st.write(f"{filename} · seção {section} · página {pages}")


def main() -> None:
    st.set_page_config(page_title="Empório da Música", page_icon="🎵")
    st.title("🎵 Empório da Música")
    st.write("Olá! Posso ajudar você a conhecer instrumentos e consultar informações da loja.")
    with st.sidebar:
        st.header("Demonstração")
        st.caption("Loja e dados fictícios. As identidades simuladas não são autenticação real.")
        identity_label = st.selectbox("Identidade de demonstração", tuple(IDENTITIES))
        st.caption("Data dos exemplos: 01/12/2026.")
        new_chat = st.button("Nova conversa", use_container_width=True)
        st.subheader("Perguntas para começar")
        for example in EXAMPLES:
            st.write(f"• {example}")

    try:
        with st.spinner("Preparando o atendimento..."):
            initialize()
            identity = IDENTITIES[identity_label]
            if (
                "conversation" not in st.session_state
                or st.session_state.active_identity != identity
                or new_chat
            ):
                reset_conversation(identity)
    except Exception as error:
        LOGGER.error("Chat initialization failed (%s)", type(error).__name__)
        st.error(
            "Não foi possível iniciar o atendimento. "
            "Verifique a configuração local e tente novamente."
        )
        return

    for message in st.session_state.messages:
        render_message(message)
    if question := st.chat_input("Escreva sua pergunta sobre a loja"):
        user_message = {"role": "user", "content": question}
        st.session_state.messages.append(user_message)
        render_message(user_message)
        try:
            with st.spinner("Consultando as informações da loja..."):
                response = st.session_state.conversation.ask(question)
            assistant_message = {
                "role": "assistant",
                "content": response.text,
                "tools": [call.name for call in response.tool_executions],
                "sources": policy_sources(response.tool_executions),
            }
        except Exception as error:
            LOGGER.error("Chat request failed (%s)", type(error).__name__)
            assistant_message = {
                "role": "assistant",
                "content": "Não consegui concluir a consulta agora. Por favor, tente novamente.",
            }
        st.session_state.messages.append(assistant_message)
        render_message(assistant_message)


if __name__ == "__main__":
    main()
