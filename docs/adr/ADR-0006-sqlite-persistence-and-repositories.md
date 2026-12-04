# ADR-0006: SQLite persistence and repository adapters

## Status

Accepted for the current assessment prototype.

## Context

Phase 02 provides eight validated operational CSV datasets: categories, products, inventory, customers, orders, order items, promotions, and store. Customer-service application code needs typed, scoped read access without depending on storage details. The evaluation fixture manifest and policy PDF are not operational records and must stay outside the relational database.

## Decision

- Use file-backed SQLite with SQLAlchemy 2.x synchronous APIs.
- Keep immutable standard-library dataclasses and status enums in the domain; expose typed Protocol contracts from emporio.application.ports.
- Put declarative ORM models, engine/session configuration, mapping, ingestion, and repository implementations under the outbound persistence adapter.
- Use integer centavos for money and exact Numeric(5, 2) decimal percentages for promotions. Preserve line-item purchase price as historical data.
- Enforce foreign keys on every SQLite connection and add database checks for nonnegative amounts/stock, positive item quantities, known order states, line and order totals, and ordered promotion dates.
- Give each repository operation its own short-lived session. Do not share sessions between threads.
- Keep schema initialization explicit. create_all creates a new schema but is not a migration mechanism; no Alembic history is introduced in this phase.
- Validate CSV inputs before writing. Load in dependency order into a uniquely named staging SQLite file within the destination directory, wrap row insertion in a transaction, verify table counts plus SQLite integrity and foreign-key checks, close all connections, and then publish using same-volume os.replace.
- Refuse ingestion when the target exists unless --rebuild is passed. A failed staging build leaves an existing destination untouched. SQLite concurrent readers are not coordinated during replacement.
- Require trusted application-provided customer scope on every order and order-item lookup. This is defense in depth, not authentication or a complete authorization system.
- Normalize search text with case-folding, repair common UTF-8-as-Latin-1 mojibake when possible, NFKD decomposition, and combining-mark removal in an SQLite connection UDF. Use parameterized instr matching, which treats wildcard characters literally. Search defaults to active products, includes inventory, sorts deterministically, and is bounded to 100 rows.
- Index category, active state, brand/model, and price for catalog filters; customer/date and status for orders; order ID for items; product and validity dates for promotions. Avoid duplicate indexes on PK/unique columns.

## Alternatives considered

- PostgreSQL: operationally unnecessary for this single-process local assessment and would require a server. PostgreSQL compatibility has not been tested.
- Raw sqlite3: smaller dependency footprint, but SQLAlchemy is already an approved stack component and provides typed declarative constraints and repository mapping.
- Async SQLAlchemy: adds complexity without an async application boundary in this phase.
- Delete-and-recreate in place: risks destroying the current valid database before replacement succeeds.
- Upsert ingestion: could silently mix datasets or partially redefine operational records; explicit rebuild is clearer for this synthetic snapshot workflow.
- Full-text search: not needed for the current small catalog and would add indexing behavior outside this phase.

## Trade-offs and limitations

SQLite is suitable for local demonstration and deterministic tests but has single-writer behavior and replacement can fail if another process holds the destination open, particularly on Windows. Staging replacement assumes source and destination are on the same filesystem. There is no migration history, concurrent rebuild lock, or database schema compatibility layer. The synthetic data is not authoritative business data. Unicode normalization removes accent distinctions, so terms differing only by diacritics may match the same records. Search is bounded but currently evaluates normalized text expressions rather than using a dedicated full-text index.

## Async integration

The persistence boundary remains synchronous. A future async application boundary can run these adapters in a worker thread/executor and must create and use each session within that worker. Alternatively, an async adapter can implement the same application contracts without adding SQLAlchemy types to the domain.

## Security considerations

ORM expressions bind query values; user text is never interpolated as SQL. Customer data has no unrestricted list method, and order ownership is enforced in the SQL predicate. This does not replace authentication, request-level authorization, or careful logging. Demonstration personal data remains synthetic.

## Future PostgreSQL migration

Repository contracts isolate application code from the database implementation, but the current database configuration, SQLite UDF search normalization, staging-file rebuild, and SQLite PRAGMA checks are backend-specific. A PostgreSQL adapter would need its own normalized-search implementation, migration process, transaction/deployment strategy, and integration tests. No PostgreSQL compatibility claim is made.
