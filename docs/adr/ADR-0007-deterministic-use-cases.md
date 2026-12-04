# ADR-0007 — Deterministic business rules and application use cases

Accepted for the synthetic assessment.

Catalog prices, stock and historical orders have structured sources. Pure functions implement policy v1.0 sections 04–09, while application services receive read-only repository protocols and a callable returning the store's local date. Bootstrap supplies the system clock. A fixed callable reproduces the snapshot. Windows requires IANA data for ZoneInfo.

A model-based decision would make arithmetic and date boundaries difficult to reproduce. Embedding rules in SQL would couple policy changes to persistence. Explicit domain outcomes keep these decisions testable with in-memory repositories. RepositoryUnavailable distinguishes a failed read from missing data.

Catalog search filters base centavos before applying the result limit. Effective price filtering would require a different repository query. Quotes round the percentage discount once using Decimal ROUND_HALF_UP, subtract it from base cents, and send overlapping offers for human review. Stored purchase prices remain authoritative.

Trusted composition supplies customer identity independently of order arguments. Anonymous reads stop before repository access. Order summaries omit customer identity and historical items are projected only when requested or displaying history. Actual authentication, retrieval of policy passages and LLM orchestration remain future work.

Section 07 treats shipped, undelivered orders as late starting the local day after the estimate. Section 08 provisionally counts receipt as day zero and includes day seven. Outside-window results concern withdrawal only. Physical-store exchanges require inspection of the goods and proof of purchase. Warranty and exceptional cases go to human review under sections 09 and 11. All return requests require a human decision. The fictional policy has not undergone legal review.
