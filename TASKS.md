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
- [ ] CI run on GitHub (workflow written, not yet run: no remote repository)
- [ ] Coverage report and threshold
- [ ] Separate DB owner/app roles and grants
- [ ] Password change / reset endpoints
- [ ] Clinical lead review of permission matrix (D-08)

## Phase 2 (not started)
- [ ] Dashboard (Next.js), report upload/import, synthetic ingestion, consents, appointments,
      notifications, patient app (Flutter)

## Phase 3 / 4 (not started)
- [ ] Adapter framework + mocks, mappings, review workflow · RLS, security/perf testing, deploy
