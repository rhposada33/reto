# ADR-0003: Hybrid Retrieval Architecture

- Status: Accepted
- Date: 2026-12-03

## Context

Customer questions may concern structured operational facts such as prices and order status, or unstructured policy content. These sources have different authority and query requirements.

## Decision

Use structured SQLite queries for operational records and ChromaDB retrieval for unstructured policy documents. Route requests to the appropriate retrieval path through application-level use cases. Preserve source, page, and section provenance for policy passages. Do not use unrestricted LLM-generated SQL or treat vector matches as authoritative operational data.

## Alternatives considered

- Put all information into a vector store, which weakens exact filtering and authority for changing operational fields.
- Store policies only as relational rows, which does not provide semantic retrieval across policy text.
- Generate SQL with the LLM, which creates safety and correctness risks.

## Trade-offs

- Two retrieval paths require clear routing and consistent schemas.
- Local ChromaDB and embedding storage require lifecycle and disk management.
- Retrieval quality depends on source quality, chunking, and metadata.

## Consequences

Operational facts must come from structured queries. Policy answers must be grounded in retrieved passages and cite relevant provenance where available. Empty or weak retrieval must not be replaced by fabricated policy content.

## Known limitations

The original CSV data and policy PDF were not provided. No schemas, ingestion, retrieval, chunking, or quality evaluation have been implemented.
