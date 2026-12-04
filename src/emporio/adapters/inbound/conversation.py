"""In-memory LangGraph conversation using the existing Gemini and tool adapters."""

from typing import Any, Literal, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from emporio.adapters.outbound.gemini import (
    SYSTEM,
    GeminiResponse,
    GeminiService,
    GeminiUnavailable,
    ToolExecution,
)


class TurnState(TypedDict):
    messages: list[Any]
    iterations: int
    executions: list[ToolExecution]


class Conversation:
    """One conversation and one trusted identity, held in memory for its lifetime."""

    def __init__(self, service: GeminiService) -> None:
        self._service = service
        self._messages: list[Any] = []
        builder = StateGraph(TurnState)
        builder.add_node("agent", self._agent)
        builder.add_node("tools", self._tools)
        builder.add_edge(START, "agent")
        builder.add_conditional_edges("agent", self._route, {"tools": "tools", "end": END})
        builder.add_edge("tools", "agent")
        self._graph = builder.compile()

    def _agent(self, state: TurnState) -> dict[str, Any]:
        response = self._service.invoke_model([SystemMessage(content=SYSTEM), *state["messages"]])
        if response.invalid_tool_calls:
            raise GeminiUnavailable("O serviço Gemini retornou argumentos de ferramenta inválidos.")
        if not response.tool_calls and not response.text:
            raise GeminiUnavailable("O serviço Gemini retornou uma resposta vazia.")
        if response.tool_calls and state["iterations"] + 1 >= self._service._max_iterations:
            raise GeminiUnavailable(
                "Limite de chamadas ao Gemini atingido antes de uma resposta final."
            )
        return {"messages": [*state["messages"], response], "iterations": state["iterations"] + 1}

    def _route(self, state: TurnState) -> Literal["tools", "end"]:
        response = state["messages"][-1]
        return "tools" if response.tool_calls else "end"

    def _tools(self, state: TurnState) -> dict[str, Any]:
        response = state["messages"][-1]
        executed = [self._service.execute_tool(call) for call in response.tool_calls]
        return {
            "messages": [*state["messages"], *(message for message, _ in executed)],
            "executions": [*state["executions"], *(execution for _, execution in executed)],
        }

    def ask(self, question: str) -> GeminiResponse:
        if not isinstance(question, str) or not question.strip() or len(question) > 4000:
            raise ValueError("Question must contain at most 4000 characters")
        # Commit only complete turns to preserve valid tool-call history after errors.
        initial: TurnState = {
            "messages": [*self._messages, HumanMessage(content=question.strip())],
            "iterations": 0,
            "executions": [],
        }
        result = self._graph.invoke(
            initial, {"recursion_limit": self._service._max_iterations * 2 + 2}
        )
        self._messages = result["messages"]
        final = self._messages[-1]
        if not isinstance(final, AIMessage):
            raise GeminiUnavailable("O serviço Gemini não retornou uma resposta final.")
        return GeminiResponse(final.text, tuple(result["executions"]))
