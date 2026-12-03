# ADR-0002: LangGraph for Agent Orchestration

- Status: Accepted
- Date: 2026-12-03

## Context

The planned customer-service agent needs state across conversation turns, conditional routing by intent, and bounded loops when a model requests tools. Tool execution and deterministic business decisions must remain in application use cases rather than becoming graph-specific business logic.

## Decision

Use LangGraph as the orchestration adapter for stateful agent workflows. Graph nodes coordinate model calls and application tools; they delegate tool work to application use cases. Keep graph state and routing concerns at the orchestration boundary, and bound tool-call iterations through configuration.

## Alternatives considered

- A handwritten orchestration loop could reduce initial dependency use but would require custom handling for state transitions, conditional flows, and future checkpointing.
- LangChain agent executors offer a higher-level abstraction but provide less explicit control of graph state and conditional workflow structure.
- A custom state machine could be considered if LangGraph proves unsuitable, but would create project-owned orchestration machinery.

## Advantages

- Explicit state transitions and conditional paths fit multi-turn interactions and tool-calling cycles.
- Orchestration remains separate from domain rules and provider implementations.
- The selected library is part of the approved stack.

## Trade-offs

- Adds a framework dependency and requires care to keep graph nodes thin.
- LangGraph-specific state must not leak into the framework-independent domain.
- Provider and framework compatibility must be checked when dependencies are resolved.

## Consequences

Graph nodes should coordinate, not implement business rules. Tool schemas must be validated and execution bounded. The current foundation does not create a graph or connect a model; those belong to later implementation phases.

## Known limitations

No workflow, persistence/checkpoint strategy, or provider compatibility has been implemented or validated. Selection of LangGraph remains an architectural decision for the planned agent phase.
