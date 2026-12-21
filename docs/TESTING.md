# CardioLink Oman: Testing Strategy

## 1. Levels
| Level | Tooling | Scope |
|---|---|---|
| Static | ruff, mypy `--strict` | All backend code |
| Unit | pytest | crypto, log redaction, config safety |
| API / integration | pytest + FastAPI TestClient + **real PostgreSQL** | Every endpoint, permissions, tenant isolation, DB constraints |
| Migration | Test session runs `alembic upgrade head` on an empty schema | Migration correctness |
| E2E (Phase 2) | Playwright (dashboard), Flutter integration tests | User journeys in EN and AR |
| Security (Phase 4) | SAST, dependency audit, DAST, pen test | |
| Performance (Phase 4) | k6 / Locust | NFR-PRF-01 |

Tests use a real database on purpose: tenant isolation, partial unique indexes and audit triggers are database behaviour and cannot be tested with mocks or SQLite.

## 2. Running
```bash
# needs PostgreSQL with database cardiolink_test owned by cardiolink
scripts/check.sh            # ruff + mypy + pytest
cd backend && ../.venv/bin/python -m pytest -q -k tenant   # subset
```
Override the DB with `CARDIOLINK_DATABASE_URL`. The suite **drops and recreates** the `public` schema of that database, so never point it at real data.

## 3. Sprint 1 test inventory (61 tests, 96% line coverage, CI gate 90%)
| File | Covers |
|---|---|
| test_health.py | /health, /ready, OpenAPI, security headers, 401 for unauthenticated |
| test_crypto_logging.py | AES-GCM roundtrip and context binding, blind index normalisation, log redaction, production refuses dev secrets |
| test_auth.py | MFA enrollment + verify, TOTP replay rejection, no tokens without MFA, generic errors, lockout, rate limiting, refresh rotation + reuse detection, logout, deactivation, auth audit without secrets |
| test_hospitals_users.py | Hospital CRUD permissions and validation, own-hospital visibility, provisioning chain, hospital_id spoofing ignored, password policy, deactivation |
| test_patients.py | Care-team management and **same-hospital isolation between clinicians**, encrypted names/DOB with whole-word EN/AR and DOB search, registration, encryption at rest, masking, duplicate MRN/NID, validation (no value echo), EN/AR search, NID exact search, pagination, **cross-hospital isolation**, platform admin denied, doctor assignment rules, audit without PHI, **no PHI in logs** |
| test_devices.py | Registration and patient link, one active generator (service + DB index), leads, explant/replace, duplicate serial across hospitals, assign flow, serial search, **cross-hospital isolation**, validation, catalogue permissions |
| test_audit.py | Append-only trigger (UPDATE/DELETE/TRUNCATE), denial auditing, hospital-scoped audit reads |
| test_break_glass.py | Emergency access grants patient + device access, audit tagging without the reason text, expiry, end early, review queue, inappropriate review revokes, rules (physicians only, reason length, max 4 h, same hospital) |
| test_db_roles.py | Runtime role cannot UPDATE/DELETE audit logs, TRUNCATE, run DDL or touch `alembic_version` (needs `CARDIOLINK_TEST_APP_ROLE`; CI provisions it) |
| test_misc_admin.py | Password change (policy, revokes sessions), hospital update permissions, manufacturer catalogue |

## 4. Rules
- Every new endpoint ships with: happy path, permission denial, cross-hospital 404, and validation tests.
- Test data is fictional and flagged DEMO; national IDs use the `99` prefix.
- A failing test blocks the next increment.
