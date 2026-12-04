# ADR-0005: Synthetic Data Strategy

- Status: Accepted
- Date: 2026-12-03

## Context

The assessment references product/order CSV files and a policy PDF, but these source files were not included in the received materials. The project needs deterministic development fixtures without presenting invented content as official store data.

## Decision

Use explicitly fictional synthetic records and fictional policies until source materials are supplied. Make generation reproducible with both a configured seed and an explicit reference date, validate schemas and references, and deliberately include edge cases. Record stable evaluation facts in a machine-readable manifest that is not an operational source for the agent. Keep ingestion replaceable through schema mapping so original datasets can be introduced without changing core business rules.

## Alternatives considered

- Wait for the source datasets, which would block development of data-independent architecture.
- Scrape or infer store data, which would not be authoritative and could introduce privacy or licensing issues.
- Mix synthetic and source records without provenance, which could mislead users and evaluations.

## Trade-offs

- Synthetic cases support repeatable testing but do not establish real-world data quality or coverage.
- Fictional policies can exercise retrieval mechanics but cannot validate actual policy answers.
- Future source schemas may require explicit transformations.

## Consequences

Clearly label generated records and policies as synthetic. Never report synthetic information as official operational data. Keep generation deterministic and test edge cases as well as ordinary records.

## Known limitations

The generated records and policies are fictional and do not measure real store behavior. The original source materials remain absent, future schema mapping may be required, and the provisional consumer-policy assumptions need legal review before any real-world use.
