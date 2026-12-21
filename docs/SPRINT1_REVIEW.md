# Sprint 1 review: backend foundation

Date 2026-12-21 · Phase 1 · Status: engineering scope complete; demo, retro and clinical sign-offs pending.

## Delivered
| Area | Result |
|---|---|
| Acceptance criteria | 12 of 12 met (evidence per criterion in `SPRINT1.md`) |
| Tests | 54 automated tests on PostgreSQL 16, passing locally and in GitHub Actions; 95% line coverage, CI gate 90% |
| Static checks | ruff clean, mypy `--strict` clean |
| Schema | 17 tables + `user_sessions`, one migration, up/down verified, no model drift |
| Security | Mandatory TOTP MFA, rotating refresh with reuse detection, lockout, rate limit, field encryption, append-only audit (trigger + grants), PHI-free logs, least-privilege runtime role |

## Files created/modified this sprint
See `CHANGELOG.md` 0.1.0 and 0.1.1, and the git history.

## Known limitations
- Rate limiter is in-process (single instance). Production needs gateway or Redis limits.
- JWT uses HS256 with a single key; key rotation and asymmetric signing are pending (D-10).
- Field-encryption keys come from environment variables; a KMS is required before production (D-02).
- No row-level security yet (D-05); isolation relies on service-layer scoping plus tests.
- Names and date of birth are not field-encrypted (D-06).
- No password reset flow (needs a verified channel), no SSO.
- Device transfer between hospitals is not supported (D-07).

## Decisions needed from the product owner / clinical lead
D-06 (field encryption scope), D-08 (staff see all hospital patients vs assigned only), and the Oman regulatory questions R-1 to R-9 in `SECURITY.md`. Full list in `ROADMAP.md`.

## Phase 2 backlog (proposed order)
1. Report ingestion foundation: object storage, secure PDF upload (type/size/AV checks), `device_reports` API, DEMO synthetic generator.
2. Structured CSV/JSON import with dry-run validation and human confirmation; duplicate handling per `DATABASE.md` §4.
3. Measurements and events read APIs (verbatim + canonical fields).
4. Consents and appointments APIs.
5. Next.js dashboard skeleton: login with MFA, patient registry and search, device registry, DEMO banner, EN/AR with RTL.
6. Flutter app skeleton: login, profile, devices with the four separate status concepts.
7. Notifications (PHI-free push payloads).
