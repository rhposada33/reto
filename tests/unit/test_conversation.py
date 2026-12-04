"""Graph routing, memory, authorization and failure tests with fake models."""

import json
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from emporio.adapters.inbound.conversation import Conversation
from emporio.adapters.inbound.gemini_tools import build_tools
from emporio.adapters.outbound.gemini import GeminiService, GeminiUnavailable
from emporio.application.orders import CustomerContext
from emporio.domain.rules import State


def tool_call(name, args, identifier):
    return {"name": name, "args": args, "id": identifier, "type": "tool_call"}


def test_multiple_tools_and_memory_across_turns():
    model, catalog, orders = Mock(), Mock(), Mock()
    catalog.search.return_value = State.MISSING
    orders.status.return_value = State.ORDER_UNAVAILABLE
    tools = build_tools(catalog, orders, Mock(), Mock(), CustomerContext("CUS-0003"))
    bound = model.bind_tools.return_value
    bound.invoke.side_effect = [
        AIMessage(
            content="",
            tool_calls=[
                tool_call("search_products", {}, "a"),
                tool_call("get_order_status", {"order_id": "ORD-0001"}, "b"),
            ],
        ),
        AIMessage(content="Primeira resposta"),
        AIMessage(content="Segunda resposta"),
    ]
    session = Conversation(GeminiService(model, tools, 5))
    first = session.ask("Olá")
    assert len(first.tool_executions) == 2
    assert json.loads(first.tool_executions[1].output)["result"] == "order_unavailable"
    orders.status.assert_called_once_with(CustomerContext("CUS-0003"), "ORD-0001")
    assert session.ask("Continue").text == "Segunda resposta"
    history = bound.invoke.call_args.args[0]
    assert any(isinstance(message, ToolMessage) for message in history)
    assert any(message.content == "Primeira resposta" for message in history)


def test_iteration_limit_and_failed_turn_do_not_corrupt_history():
    model = Mock()
    bound = model.bind_tools.return_value
    bound.invoke.side_effect = [
        AIMessage(content="", tool_calls=[tool_call("unknown", {}, "x")]),
        AIMessage(content="Depois"),
    ]
    session = Conversation(GeminiService(model, [], 1))
    with pytest.raises(GeminiUnavailable, match="Limite"):
        session.ask("Falha")
    assert session.ask("Nova pergunta").text == "Depois"
    assert not any(message.content == "Falha" for message in bound.invoke.call_args.args[0])


def test_tool_errors_become_tool_messages_and_provider_failure_is_safe():
    model = Mock()
    bound = model.bind_tools.return_value
    bound.invoke.side_effect = [
        AIMessage(content="", tool_calls=[tool_call("unknown", {}, "x")]),
        AIMessage(content="Não consegui consultar."),
        TimeoutError("private internal error"),
    ]
    session = Conversation(GeminiService(model, [], 3))
    result = session.ask("Consultar")
    assert json.loads(result.tool_executions[0].output)["error"] == "tool_execution_failed"
    with pytest.raises(GeminiUnavailable) as error:
        session.ask("Outra")
    assert "private internal error" not in str(error.value)
