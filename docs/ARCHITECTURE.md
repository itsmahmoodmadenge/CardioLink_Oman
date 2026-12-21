# CardioLink Oman: Architecture Specification

Version 0.1 · 2026-12-21 · Status: draft for review

## 1. Context

```mermaid
flowchart LR
  P[Patient<br/>Flutter app] -->|HTTPS| GW
  D[Physician / nurse<br/>Next.js dashboard] -->|HTTPS| GW
  GW[TLS termination<br/>API gateway / WAF] --> API[CardioLink API<br/>FastAPI modular monolith]
  API --> DB[(PostgreSQL 16<br/>encrypted volume)]
  API --> OBJ[(Object storage<br/>report PDFs, encrypted)]
  API --> SM[Secrets manager]
  API -. Phase 3, only when officially authorized .-> V[Manufacturer systems<br/>Abbott · Medtronic · Boston Scientific · BIOTRONIK]
  H[Hospital staff upload<br/>PDF / CSV / JSON] --> D
```

No arrow to a manufacturer system is live. All vendor connections are `PENDING` (see `INTEGRATION.md`).

## 2. Architectural style: modular monolith (ADR-0001)

One deployable FastAPI service with strict internal module boundaries. Chosen because the team is small, the domain is still being discovered, and transactional consistency across patient, device and audit data matters more than independent scaling. Modules can be extracted later along the same seams (the integrations/ingestion module is the most likely first candidate).

### 2.1 Layering per module

```
app/modules/<module>/
  router.py    HTTP only: parse, call service, serialise. Declares the permission it needs.
  schemas.py   Pydantic request/response models. Validation lives here.
  service.py   Business rules, tenant scoping, audit calls. No HTTP objects except Request for audit context.
app/models/    SQLAlchemy models, grouped by domain (identity, clinical, devices, reports, audit)
app/core/      Cross-cutting: config, db session, crypto, security, permissions, errors, logging, rate limiting
```

Rule: a module calls another module only through its `service.py` public functions, never through its router.

### 2.2 Module map

| # | Module | Sprint 1 status | Notes |
|---|---|---|---|
| 1 | Authentication | Implemented | Password + TOTP MFA, JWT access, rotating refresh sessions |
| 2 | Users and roles | Implemented | Role matrix in `core/permissions.py` |
| 3 | Hospitals | Implemented | Tenant root |
| 4 | Patients | Implemented | Encrypted national ID / phone, search, doctor assignment |
| 5 | Physicians | Implemented as users with role `physician`; care teams in `patient_doctors` (physicians and nurses) | Separate profile table deferred (D-09) |
| 6 | Devices | Implemented | Register, link to patient, explant |
| 7 | Manufacturers | Implemented (catalogue) | |
| 8 | Device models | Implemented (catalogue) | |
| 9 | Device reports | Schema only | Phase 2 |
| 10 | Measurements | Schema only | Phase 2 |
| 11 | Device events | Schema only | Phase 2 |
| 12 | Report reviews | Schema only | Phase 3 |
| 13 | Consents | Schema only | Phase 2 |
| 14 | Notifications | Not started | Phase 2 |
| 15 | Appointments | Schema only | Phase 2 |
| 16 | Integrations | Schema only (`integration_connections`) | Phase 3 adapters |
| 17 | Audit logs | Implemented | Append-only, DB-enforced |

## 3. Key design decisions

### 3.1 Multi-tenancy (ADR-0002)
- Shared database, shared schema, `hospital_id` on every tenant-owned row.
- Every service query for clinical data filters by `CurrentUser.hospital_scope()`. The hospital comes from the authenticated user record, **never from the request body**.
- Requests for another tenant's resource return **404**, not 403, so IDs from other hospitals cannot be probed.
- `platform_admin` has no hospital scope and no patient/device permissions at all.
- **Care-team access (D-08, ADR-0007):** physicians and nurses see only patients on whose care team they are (`patient_doctors`), and only those patients' devices (plus unassigned stock devices, which carry no PHI). Hospital admins see the whole hospital registry and manage care teams. A clinician who registers a patient joins the care team automatically.
- **Break-glass (D-15, ADR-0008):** a physician outside the care team can get up to 4 hours of access by giving a reason. Reads during that time are audited with `access=break_glass`, and every grant waits in the hospital admin's review queue.
- Phase 4 adds PostgreSQL row-level security as a second, independent layer (D-05).

### 3.2 Authentication (ADR-0003)
- Argon2id password hashing; constant-time behaviour for unknown users.
- Login is two-step for clinical roles: password → TOTP. First login forces TOTP enrollment. Password-only login never yields an access token for a clinical account while `MFA_ENFORCED=true` (startup refuses `false` in production).
- Access token: HS256 JWT, 15 minutes, carries `sub`, `role`, `hid`. User state (active, role, hospital) is re-read from the DB on every request, so deactivation is immediate.
- Refresh token: opaque 384-bit random value, stored as SHA-256, rotated on every use. Reuse of a rotated token revokes every session of that user.
- TOTP replay protection: last accepted time-step is stored per user.
- Planned: asymmetric signing (ES256) with key rotation once there is more than one token consumer (D-10).

### 3.3 Field-level encryption (ADR-0005)
- AES-256-GCM with per-value random nonce and the column name bound as associated data, so a ciphertext cannot be moved between columns.
- Exact-match search and uniqueness via HMAC-SHA256 "blind index" with a separate key. Device serial index is keyed per manufacturer.
- Encrypted: patient names (EN/AR), date of birth, national ID, phone, device serial, TOTP secret, (Phase 2/3) clinical notes and appointment notes.
- Name search uses per-hospital blind indexes of each normalised word (case, accents, Arabic diacritics and letter variants folded), so search matches **whole words only**; DOB search is exact. The registry is ordered by MRN because the database cannot sort encrypted names (ADR-0006).
- Keys come from the environment today; production must use a KMS/HSM-backed secrets manager with envelope encryption and a key-version byte (already reserved as the first ciphertext byte).

### 3.4 Transactions and errors
- One DB transaction per request (`DbSession` dependency). The commit runs **before** the response is sent, so a commit failure is never reported as success.
- Audit rows for successful actions are written in the same transaction as the change. Denials and failures are written in an independent transaction so they survive the rollback.
- Errors are RFC 9457 `application/problem+json`. Validation errors list field locations, never the submitted values.

### 3.5 Observability
- `structlog` JSON logs with a request ID (accepted from `X-Request-ID` or generated) and route template only (no query strings).
- PHI redaction processor as a safety net; a test asserts no PHI reaches stdout.
- `/health` (liveness) and `/ready` (DB check).

### 3.6 Data provenance (Phase 2+, schema ready)
Every report, measurement and event keeps: source type, source system, external ID, verbatim source code/label/value/unit, source timestamp, receipt timestamp, content hash, parser name/version. Canonical fields are nullable and filled only by a reviewed mapping with a `mapping_version`. See `INTEGRATION.md`.

## 4. Deployment view (target, to be confirmed)

| Component | Proposal | Open decision |
|---|---|---|
| Hosting | In-country cloud or hospital data centre | D-01 data residency |
| API | Container, ≥2 replicas behind TLS load balancer | |
| DB | Managed PostgreSQL 16, encrypted storage, PITR | |
| Object storage | S3-compatible, server-side encryption, private bucket | |
| Secrets | KMS-backed secrets manager | D-02 |
| Rate limiting | Gateway + Redis (in-process limiter is single-instance only) | |

## 5. Technology choices

| Concern | Choice | Reason |
|---|---|---|
| API | FastAPI 0.1xx, Pydantic v2 | Typed, OpenAPI out of the box |
| ORM / migrations | SQLAlchemy 2 typed mappings, Alembic | Mature, explicit transactions |
| DB | PostgreSQL 16 | JSONB, partial unique indexes, RLS, strong constraints |
| Enums | VARCHAR + CHECK (ADR-0004) | Easier to evolve than native PG enums |
| Dashboard | Next.js + TypeScript (Phase 2) | Per brief |
| Mobile | Flutter (Phase 2) | Per brief |
