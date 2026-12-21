# Changelog

Format: Keep a Changelog. Versions follow SemVer.

## [0.3.0] - 2026-12-21 (break-glass access, D-15)
### Added
- Emergency access: `POST /break-glass` (physicians; reason required; up to 4 hours),
  `POST /break-glass/{id}/end`, `GET /break-glass` (admin review queue), and
  `POST /break-glass/{id}/review` (inappropriate ends access). Reads during a grant are
  audited with `access=break_glass`; the reason is encrypted and kept out of the audit log.
- Migration 0003 (`break_glass_grants`), ADR-0008. Tests: 61.

## [0.2.0] - 2026-12-21 (privacy decisions D-06, D-08)
### Changed
- Patient names (EN/AR) and date of birth are now encrypted. Name search matches whole words
  (case, accents, Arabic diacritics and letter variants folded) through per-hospital blind
  indexes; DOB search is exact; registry ordered by MRN. Migration 0002 encrypts existing rows
  (and decrypts on downgrade).
- Physicians and nurses can only access patients on their care team and those patients'
  devices. Hospital admins keep whole-hospital access. A registering clinician joins the
  care team automatically.
- **Breaking API:** `POST /patients/{id}/doctors` → `POST /patients/{id}/care-team`
  (`staff_user_id`, nurses allowed); new `DELETE /patients/{id}/care-team/{staff_user_id}`;
  `doctors` → `care_team` in patient responses; new `date_of_birth` search parameter.
### Added
- ADR-0006, ADR-0007; decisions D-15 (break-glass) and D-16 recorded as open.

## [0.1.1] - 2026-12-21 (Sprint 1 days 12-14)
### Added
- CI: coverage report (95%) with a 90% gate; coverage artifact; app-role provisioning step.
- Least-privilege runtime DB role: `infrastructure/sql/create_app_role.sql`,
  `python -m app.db_grants`, separate migration URL; docker-compose runs the API as that role.
- `POST /api/v1/auth/password` (policy check, revokes all sessions, audited).
- `docs/SPRINT1_REVIEW.md`. Tests: 54.

## [0.1.0] - 2026-12-21 (Sprint 1 foundation)
### Added
- Repository structure, `.gitignore`, `.env.example`, dev scripts, docker-compose, CI workflow.
- Documentation: SRS, architecture, database + ERD, API, security, integration, clinical
  safety, testing, roadmap with open decisions and dependencies, Sprint 1 plan, ADR-0001..0005.
- Backend (FastAPI modular monolith): settings with production safety checks, per-request
  transactions committed before response, RFC 9457 errors, structured PHI-redacting logs,
  request IDs, security headers, `/health`, `/ready`.
- Schema for all 17 tables (incl. `user_sessions`), initial Alembic migration, append-only
  audit triggers.
- Authentication: Argon2id, mandatory TOTP MFA for clinical roles with replay protection,
  JWT access tokens, rotating refresh sessions with reuse detection, lockout, rate limiting.
- Users/roles, hospitals, patients (encrypted national ID/phone, EN/AR search, physician
  assignment), device catalogue, devices (encrypted serial, link/assign/explant, one active
  generator per patient), hospital audit log query.
- DEMO seed data (fictional; manufacturer integrations marked PENDING).
- 49 automated tests on PostgreSQL; ruff and mypy --strict clean.
