# ADR-0002: Hospital tenant isolation

- Status: Accepted (2026-12-21)
- Context: Multiple hospitals share one platform. Leaking one hospital's patients to another is the most serious privacy failure.
- Decision: Shared schema with `hospital_id` on every tenant-owned row. The tenant is taken from the authenticated user's DB record, never from request input. Services always filter by it; foreign IDs return 404. Platform admins have no clinical permissions. Automated tests cover isolation for every resource. PostgreSQL row-level security will be added as an independent second layer (Phase 4, D-05).
- Alternatives: Schema-per-tenant or DB-per-tenant (stronger isolation, heavier operations and migrations). Revisit if a hospital contractually requires physical separation.
