# CardioLink Oman: Roadmap, Open Decisions and External Dependencies

## 1. Phases

| Phase | Scope | Exit criteria |
|---|---|---|
| **1 (Sprint 1, current)** | Repo, docs, DB design, backend foundation, auth + MFA, hospitals, users, patients, devices, audit | All Sprint 1 acceptance criteria pass (see `SPRINT1.md`) |
| 2 | Physician dashboard (Next.js), report upload/import, synthetic ingestion, consents, appointments, notifications, patient app (Flutter) | Dashboard + app E2E tests in EN/AR; DEMO banner everywhere DEMO data appears |
| 3 | Vendor adapter framework, mock adapters, IDCO/FHIR evaluation, mapping tables, clinical review workflow, alert rules from approved specs | Review sign-off flow tested; mapping docs reviewed by clinician |
| 4 | RLS, security testing, pen test, performance tests, backup/restore drills, deployment hardening, documentation | Pen test findings closed; restore drill evidence; go-live checklist |

AI module: interface stub in Phase 3, synthetic-data experiments only; no real-data use before the validation steps in `CLINICAL_SAFETY.md` §6.

## 2. Unresolved decisions

| ID | Decision | Owner | Default until decided |
|---|---|---|---|
| D-01 | Hosting and data residency (in-country cloud vs hospital DC) | Product + legal + hospital IT | Assume data must stay in Oman |
| D-02 | Secrets manager / KMS provider | Engineering + hosting | Env vars in dev only |
| D-03 | Named clinical safety lead and sign-off process | Clinical sponsor | Engineering drafts, no clinical claims |
| D-04 | Clinical record retention periods | Legal | No hard deletes |
| D-05 | Add PostgreSQL row-level security now or in Phase 4 | Engineering | Phase 4 |
| D-06 | Which further fields need field-level encryption (names, DOB) | Product owner | **Decided 2026-12-21:** names (EN/AR) and DOB encrypted; whole-word name search and exact DOB search via blind indexes (ADR-0006) |
| D-07 | Device transfer between hospitals (patient moves) | Clinical + product | Serial is unique platform-wide; transfer not supported yet |
| D-08 | Confirm role/permission matrix, especially nurse and physician scope (all hospital patients vs assigned only) | Product owner | **Decided 2026-12-21:** physicians and nurses see only patients on their care team; hospital admins keep hospital-wide registry access (ADR-0007). Break-glass emergency access still to be designed (D-15) |
| D-09 | Separate physician profile table (specialty, license verification) | Product | Use `users` + `license_number` |
| D-10 | Move JWT signing to asymmetric keys (ES256) with rotation | Engineering | HS256 single-service |
| D-11 | Password policy and SSO per hospital | Hospital IT | 12+ chars, 3 classes, TOTP |
| D-12 | Patient identity verification for app onboarding | Hospital + legal | Hospital-issued invite code (Phase 2) |
| D-13 | Push notification provider and PHI-free payload policy | Product | No PHI in push payloads |
| D-14 | Which hospitals pilot, and their EHR/HIS integration needs | Business | None |
| D-15 | Break-glass access for urgent care of a patient not on the clinician's care team | Product owner | **Decided 2026-12-21:** physicians only; reason required; up to 4 hours; every use audited and queued for hospital admin review; inappropriate review ends access (ADR-0008). Push/email alerts to admins come with notifications in Phase 2 |
| D-16 | Should hospital admins keep full registry access, or see demographics only | Product owner | **Decided 2026-12-21:** admins keep whole-hospital access |

## 3. External dependencies

| Dependency | Needed for | Status |
|---|---|---|
| Official data-access agreements and technical documentation from Abbott, Medtronic, Boston Scientific, BIOTRONIK | Any vendor integration | Not started. All integrations PENDING |
| Legal opinion on PDPL (RD 6/2022 + MD 34/2024), health data permits, cross-border transfer | Hosting, consent design | Not started |
| MoH / competent authority guidance on medical-device or health-software status | Scope of clinical features | Not started |
| Pilot hospital security assessment and VAPT requirements | Go-live | Not started |
| Clinical lead to approve alert specifications and mapping tables | Phase 3 | Not started |
| Arabic medical translation review | Phase 2 UI and consent forms | Not started |
| Apple / Google developer accounts under the operating entity | Mobile release | Not started |
