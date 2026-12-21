# Task checklist

## Phase 1 / Sprint 1
- [x] Inspect workspace (empty; new repository)
- [x] Project structure, gitignore, env example, changelog
- [x] SRS, architecture, database/ERD, API, security, integration, clinical safety, testing docs
- [x] Sprint 1 breakdown, open decisions, external dependencies
- [x] Models for all tables, initial migration, audit immutability triggers
- [x] Core: config, DB transactions, errors, logging, crypto, security
- [x] Auth with MFA, refresh rotation, lockout, rate limit
- [x] Users/roles, hospitals, patients, devices, audit query
- [x] Tenant isolation tests for every resource
- [x] DEMO seed, Docker, scripts
- [x] CI on GitHub Actions (lint, mypy, tests on PostgreSQL)
- [x] Coverage report and 90% gate
- [x] Separate DB owner/app roles and grants
- [x] Password change endpoint
- [x] Sprint review document
- [ ] Password reset (needs verified channel, Phase 2)
- [x] Apply D-06 (encrypt names/DOB) and D-08 (care-team access)
- [x] Break-glass access (D-15)
- [ ] Admin alerts for new break-glass grants (with Phase 2 notifications)
- [ ] Sprint demo + retro with the team
- [ ] Clinical lead review of permission matrix (D-08)

## Phase 2 (not started)
- [ ] Dashboard (Next.js), report upload/import, synthetic ingestion, consents, appointments,
      notifications, patient app (Flutter)

## Phase 3 / 4 (not started)
- [ ] Adapter framework + mocks, mappings, review workflow · RLS, security/perf testing, deploy
