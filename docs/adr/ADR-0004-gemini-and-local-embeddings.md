# ADR-0004: Gemini and Local Embeddings

- Status: Accepted
- Date: 2026-12-03

## Context

The agent needs a generative model for language understanding and response drafting, and an embedding model for policy retrieval. The two capabilities should remain independently configurable and testable.

## Decision

Use Google Gemini through the approved LangChain integration as the initial generative provider, with the model identifier configurable and Gemini 2.5 Flash treated as provisional pending availability verification. Use `intfloat/multilingual-e5-small` locally through Sentence Transformers for embeddings. Format E5 queries and passages with the prefixes required by the model. Keep provider credentials optional until the Gemini adapter is initialized.

## Alternatives considered

- Use a single hosted provider for generation and embeddings, which couples retrieval to that provider and may add recurring service requirements.
- Use a hosted embedding API, which introduces another network dependency and potentially sends policy text externally.
- Use a different local multilingual model, which would require a separate quality and resource evaluation.

## Trade-offs

- Local embeddings avoid a per-request embedding service but require an initial model download and local compute/storage.
- Gemini availability, quotas, and API behavior can change.
- Optional dependency groups make installation lighter but require selecting the appropriate extras when those integrations are implemented.

## Consequences

Configuration must separate LLM model/provider settings from the embedding model. Deterministic tests must not require credentials or download models. Provider-specific failures must be handled at the adapter boundary.

## Known limitations

No Gemini call or embedding computation has been implemented. Model availability and end-to-end compatibility have not yet been evaluated against actual store data.
