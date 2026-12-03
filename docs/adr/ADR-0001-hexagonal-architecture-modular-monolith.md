# ADR-0001: Hexagonal Architecture and Modular Monolith

- Status: Accepted
- Date: 2026-12-03

## Context

The project is a technical-assessment prototype for a customer-service agent. It needs clear boundaries between business rules, use cases, external interfaces, and infrastructure, while remaining straightforward to run and review as one application.

## Decision

Use a pragmatic Hexagonal Architecture inside a Modular Monolith. Keep domain rules independent of frameworks and providers. Application use cases depend on domain concepts and meaningful ports; inbound and outbound adapters implement external boundaries. A composition root loads configuration and wires implementations. Dependencies point inward toward the application core.

## Alternatives considered

- A conventional layered application could be simpler initially, but often allows infrastructure dependencies to leak into business logic.
- Microservices would add deployment, communication, and operational complexity without independent scaling or ownership needs in this single-assessment project.
- A fully abstracted enterprise architecture would add indirection without current use cases to justify it.

## Advantages

- Business rules can be tested without databases, web frameworks, or LLM credentials.
- Adapters can be replaced while keeping the core behavior stable.
- A single deployable application keeps local development and assessment review manageable.

## Trade-offs

- Ports and composition add some structure and files.
- The modular monolith requires discipline to keep module boundaries clear.
- Future replacement of source datasets may require explicit schema mapping.

## Consequences

Do not add abstractions until a real boundary requires one. Use constructor injection and keep provider-specific and persistence-specific code outside the domain. Deploy as one application unless a concrete requirement later justifies separating a service.

## Known limitations

The architecture has only been established as package structure and guidance; no application modules, ports, adapters, or deployment configuration have been implemented yet.
