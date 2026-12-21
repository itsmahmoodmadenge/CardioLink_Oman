# Sprint 1 (14 days): Backend foundation

**Objective:** a working backend foundation with hospital, user, patient and device management.

Status legend: ✅ done in this delivery · 🔜 remaining in Sprint 1

## Day-by-day plan

| Day | Work | Status |
|---|---|---|
| 1 | Inspect workspace, repo structure, `.gitignore`, `.env.example`, CHANGELOG, task list | ✅ |
| 2 | SRS, architecture, security, clinical safety, integration docs; ADRs 0001-0005 | ✅ |
| 3 | Database design, ERD, SQLAlchemy models for all 17 tables, initial Alembic migration (up/down verified) | ✅ |
| 4 | Core: settings with production safety checks, DB session/transactions, problem+json errors, structured PHI-safe logging, request IDs, security headers, health/ready | ✅ |
| 5 | Crypto: AES-GCM field encryption, blind indexes, masking; Argon2id; JWT; TOTP | ✅ |
| 6 | Auth: login, MFA enrollment/verify with replay protection, refresh rotation + reuse detection, logout, lockout, rate limiting | ✅ |
| 7 | Users and roles: permission matrix, provisioning chain, deactivation; hospitals module | ✅ |
| 8 | Patients: register, search (EN/AR, MRN, NID), update, physician assignment; audit | ✅ |
| 9 | Devices: catalogue, registration, patient link, explant; one active generator rule | ✅ |
| 10 | Audit: append-only triggers, denial auditing, hospital audit query; test suite (49 tests), ruff + mypy strict | ✅ |
| 11 | DEMO seed, Docker/compose, dev scripts, README run instructions | ✅ |
| 12 | CI pipeline (GitHub Actions: lint, type, test with PostgreSQL service); coverage report and 90% threshold | ✅ |
| 13 | Hardening: separate DB roles (owner vs app) and grants; `audit_logs` INSERT/SELECT only; password change endpoint | ✅ (clinical review of permission matrix, D-08, still open) |
| 14 | Sprint review document, Phase 2 backlog (`SPRINT1_REVIEW.md`); live demo and retro need the team | ✅ doc / 🔜 meeting |

## Acceptance criteria

| Criterion | Evidence | Status |
|---|---|---|
| FastAPI starts successfully | `uvicorn app.main:app` started; `/ready` returned `{"status":"ready","database":"ok"}` | ✅ |
| PostgreSQL connection works | `/ready`, and full test suite on PostgreSQL 16 | ✅ |
| Alembic migrations execute | `alembic upgrade head` → `downgrade base` → `upgrade head`; `alembic check` reports no drift; tests build schema via migration | ✅ |
| Hospital can be created | `test_platform_admin_creates_hospital` | ✅ |
| Doctor can authenticate | `test_doctor_full_login_flow_with_mfa` | ✅ |
| Patient can be registered | `test_register_patient_masks_and_encrypts_identifiers` | ✅ |
| Device can be registered | `test_register_device_and_link_to_patient` | ✅ |
| Patient-device relationship works | link at registration, assign, explant/replace, `/patients/{id}/devices` tests | ✅ |
| Role-based permissions work | provisioning chain, nurse/physician/platform-admin denial tests | ✅ |
| Cross-hospital data access is prevented | `test_cross_hospital_patient_access_is_prevented`, `test_cross_hospital_device_access_prevented`, user/hospital/audit scoping tests | ✅ |
| Automated tests pass | 54 passed locally and on GitHub Actions, coverage 95% (gate 90%) | ✅ |
| OpenAPI documentation is available | `/api/v1/openapi.json`, `/docs`, `/redoc`; `test_openapi_available` | ✅ |
