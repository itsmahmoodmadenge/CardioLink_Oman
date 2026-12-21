# ADR-0001: Modular monolith backend

- Status: Accepted (2026-12-21)
- Context: Small team, evolving domain, strong need for transactional consistency between clinical data and audit records, and one security boundary to harden.
- Decision: One FastAPI service, modules under `app/modules/<name>` with router / schemas / service layers. Modules interact only through service functions. Models live in `app/models` grouped by domain so a single Alembic history covers the schema.
- Consequences: Simple deployment and transactions. Risk of coupling is managed by the layering rule and code review. Ingestion/integrations can be extracted into a worker later without changing the data model.
