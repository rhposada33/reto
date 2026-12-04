"""Deterministic tests for Gemini tool execution and customer scope."""

import json
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage
from pydantic import ValidationError

from emporio.adapters.inbound.gemini_tools import build_tools
from emporio.adapters.outbound.gemini import GeminiService, GeminiUnavailable, create_gemini_service
from emporio.application.orders import CustomerContext
from emporio.config import Settings
from emporio.domain.rules import State


@pytest.fixture
def dependencies():
    catalog, orders, store, policies = Mock(), Mock(), Mock(), Mock()
    orders.status.return_value = State.LOGIN
    orders.returns.return_value = State.LOGIN
    tools = build_tools(catalog, orders, store, policies, CustomerContext())
    return tools, catalog, orders, store, policies


def test_tool_arguments_and_authorization(dependencies):
    tools, catalog, orders, _, _ = dependencies
    by_name = {tool.name: tool for tool in tools}
    assert len(tools) == 7
    result = json.loads(by_name["get_order_status"].invoke({"order_id": "ORD-0001"}))
    assert result["result"] == "authentication_required"
    assert orders.status.call_args.args == (CustomerContext(), "ORD-0001")
    for args in ({"order_id": "ORD-0001", "customer_id": "CUS-0001"}, {"order_id": ""}):
        with pytest.raises(ValidationError):
            by_name["get_order_status"].invoke(args)
    with pytest.raises(ValidationError):
        by_name["search_products"].invoke({"max_price_cents": -1})
    assert catalog.search.call_count == 0


def test_verified_customer_scope_is_injected_by_application():
    orders = Mock()
    orders.status.return_value = State.ORDER_UNAVAILABLE
    orders.returns.return_value = State.ORDER_UNAVAILABLE
    trusted = CustomerContext("CUS-0001")
    tools = build_tools(Mock(), orders, Mock(), Mock(), trusted)
    by_name = {tool.name: tool for tool in tools}
    by_name["get_order_status"].invoke({"order_id": "ORD-0002"})
    by_name["assess_return_eligibility"].invoke({"order_id": "ORD-0002", "reason": "defect"})
    orders.status.assert_called_once_with(trusted, "ORD-0002")
    orders.returns.assert_called_once_with(trusted, "ORD-0002", "defect")
    with pytest.raises(ValidationError):
        by_name["assess_return_eligibility"].invoke(
            {"order_id": "ORD-0002", "reason": "defect", "customer_id": "CUS-0002"}
        )


def test_native_tool_execution_and_final_response(dependencies):
    tools, catalog, _, _, _ = dependencies
    catalog.search.return_value = State.MISSING
    model = Mock()
    bound = model.bind_tools.return_value
    bound.invoke.side_effect = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "search_products",
                    "args": {"available": True},
                    "id": "one",
                    "type": "tool_call",
                }
            ],
        ),
        AIMessage(content="Não encontrei produtos."),
    ]
    answer = GeminiService(model, tools, 3).ask("Tem produtos?")
    assert answer.text == "Não encontrei produtos."
    assert answer.tool_executions[0].name == "search_products"
    assert json.loads(answer.tool_executions[0].output)["result"] == "not_found"
    assert catalog.search.call_args.args[0].available is True
    assert bound.invoke.call_count == 2


def test_provider_errors_invalid_tools_and_iteration_limit(dependencies):
    tools, _, _, _, _ = dependencies
    model = Mock()
    model.bind_tools.return_value.invoke.side_effect = TimeoutError("sensitive detail")
    with pytest.raises(GeminiUnavailable, match="Gemini") as error:
        GeminiService(model, tools, 2).ask("Olá")
    assert "sensitive detail" not in str(error.value)
    with pytest.raises(GeminiUnavailable, match="GOOGLE_API_KEY"):
        create_gemini_service(Settings(google_api_key="", _env_file=None), tools)
    model.bind_tools.return_value.invoke.side_effect = None
    model.bind_tools.return_value.invoke.return_value = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "get_order_status",
                "args": {"order_id": "ORD-1", "customer_id": "CUS-1"},
                "id": "two",
                "type": "tool_call",
            }
        ],
    )
    with pytest.raises(GeminiUnavailable, match="Limite"):
        GeminiService(model, tools, 1).ask("Pedido")
