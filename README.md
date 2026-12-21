# CardioLink Oman

Secure multi-vendor platform for managing information about patients with cardiac implantable
electronic devices (CRT-D first; CRT-P, ICD and pacemaker next). Oman-first, GCC later.

> **Status: Phase 1 / Sprint 1, backend foundation.** Information management for
> clinician-supervised review only. It does not program devices, control therapy or diagnose.
> **No manufacturer integration exists.** Abbott, Medtronic, Boston Scientific and BIOTRONIK
> integrations are all **PENDING** official authorization. No regulatory approval is claimed.

## Repository layout
```
docs/            SRS, architecture, database/ERD, API, security, integration, clinical safety,
                 testing, roadmap + open decisions, Sprint 1 plan, ADR/
backend/         FastAPI modular monolith (Python 3.12+, SQLAlchemy 2, Alembic, PostgreSQL 16)
dashboard/       Next.js physician dashboard (Phase 2, not started)
mobile/          Flutter patient app (Phase 2, not started)
infrastructure/  docker-compose for local development
scripts/         dev setup, run, seed, check
tests/           cross-app E2E (Phase 2+); backend tests are in backend/tests
```

## Quick start (local development)
```bash
# 1. PostgreSQL 16 (Docker) — also creates the cardiolink_test database
cp .env.example .env            # then set the three keys (commands inside the file)
docker compose -f infrastructure/docker-compose.yml up -d db

# 2. Python env + migrations
scripts/dev_setup.sh

# 3. Fictional DEMO data (refuses to run in production)
scripts/seed_demo.sh

# 4. Run the API → http://localhost:8000/docs
scripts/run_api.sh

# 5. Lint + type-check + tests with coverage (54 tests, uses cardiolink_test, drops its schema)
scripts/check.sh
```
Or run the whole stack: `docker compose -f infrastructure/docker-compose.yml up --build`.

DEMO accounts after seeding (password from `CARDIOLINK_SEED_PASSWORD`):
`platform.admin@demo.example.org`, and for each DEMO hospital `hospital_admin.demo-mct@…`,
`physician.demo-mct@…`, `nurse.demo-mct@…` (and `…demo-sll@…`). Clinical accounts must enroll
TOTP on first login: `POST /api/v1/auth/login` → `/auth/mfa/enroll` → `/auth/mfa/verify`.

## Key documents
- Requirements: `docs/SRS.md` · Architecture: `docs/ARCHITECTURE.md` · Database/ERD: `docs/DATABASE.md`
- API: `docs/API.md` (live: `/api/v1/openapi.json`) · Security: `docs/SECURITY.md`
- Integrations and standards (IDCO, FHIR, CardX-CIED): `docs/INTEGRATION.md`
- Clinical safety: `docs/CLINICAL_SAFETY.md` · Sprint plan: `docs/SPRINT1.md`
- Open decisions and dependencies: `docs/ROADMAP.md` · Task list: `TASKS.md` · `CHANGELOG.md`
