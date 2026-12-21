# CardioLink Oman: Security and Privacy

Version 0.1 · 2026-12-21. This is an engineering design, not a compliance certification. Nothing here claims regulatory approval.

## 1. Threat model summary

| Asset | Main threats | Controls (✓ implemented in Sprint 1, ◻ planned) |
|---|---|---|
| Patient identity and clinical data | Cross-tenant access, insider browsing, DB theft, log leakage | ✓ tenant scoping + 404 on foreign IDs; ✓ audit of every read/write; ✓ field encryption of names, DOB, national ID, phone, serial; ✓ care-team-only access for clinicians; ✓ break-glass access with reason, expiry and admin review; ✓ PHI-free logs (tested); ◻ RLS; ◻ volume encryption in hosting |
| Clinical accounts | Credential stuffing, phishing, session theft | ✓ Argon2id; ✓ mandatory TOTP MFA for clinical roles; ✓ lockout + rate limit; ✓ 15-min access tokens; ✓ rotating refresh with reuse detection; ✓ immediate deactivation; ◻ hospital SSO; ◻ WebAuthn |
| Audit trail | Tampering to hide access | ✓ DB triggers block UPDATE/DELETE/TRUNCATE; ✓ runtime role has no UPDATE/DELETE grant; ◻ export to WORM storage |
| Vendor credentials (future) | Leakage, misuse | ✓ schema stores only a secret *reference*; ◻ secrets manager; ◻ per-connection scopes |
| Uploaded reports (Phase 2) | Malware, oversized files, path traversal, polyglots | ◻ MIME sniffing + extension allow-list, size limits, AV scan, random object keys, no direct public URLs |

## 2. Controls in detail

### 2.1 Encryption in transit
TLS 1.2+ terminated at the gateway; HSTS set by the API in production. Internal hops (gateway → API → DB) must also use TLS in production (`sslmode=verify-full`).

### 2.2 Encryption at rest
- Volume/storage encryption for DB, backups and object storage (hosting responsibility, D-01/D-02).
- Field-level AES-256-GCM for sensitive identifiers (`app/core/crypto.py`), column name bound as AAD. Version byte reserved for key rotation.
- Separate blind-index key. Losing the index key only breaks lookup; losing the encryption key loses data: keys must be in a KMS with backup.

### 2.3 Authentication and sessions
See ARCHITECTURE §3.2. Password policy: ≥12 chars and three character classes (to be aligned with hospital policy, D-11). Generic error message for all login failures.

### 2.4 Authorization
- Role → permission matrix in one file. Every route declares its permission via `require(Perm.X)`.
- Tenant scoping in services using the hospital from the DB user record.
- Platform admins cannot read clinical data.
- Denials are audited (`authz.denied`).

### 2.5 Logging
- JSON logs, request ID, route template, status, duration. No query strings, no bodies.
- Redaction processor for known PHI/secret keys as a safety net.
- Run uvicorn with `--no-access-log` (its access log includes query strings).

### 2.6 Rate limiting
Per-IP and per-account login limits (in-process). Production: enforce at the gateway and back the app limiter with Redis.

### 2.7 Secrets management
- Never in git. `.env` is git-ignored; `.env.example` has no real values.
- App refuses to start in `production` with development keys or with MFA disabled.
- Production: KMS-backed secrets manager, rotation runbook (Phase 4).

### 2.8 Backup and recovery (Phase 4 deliverable; targets to confirm)
- PostgreSQL PITR with WAL archiving; daily full backups, encrypted, stored in a second location inside the permitted jurisdiction.
- Proposed RPO 15 min, RTO 4 h. Quarterly restore drill with documented evidence.
- Encryption keys backed up separately from data backups.

## 3. Consent and access workflow (design)
1. Patient is registered by hospital staff (legal basis: provision of care, to be confirmed by counsel).
2. Before remote-monitoring data is processed, a `remote_monitoring` consent is recorded with policy version and language (Arabic/English).
3. Mobile app access requires `mobile_app_access` consent and identity verification by the hospital.
4. Cross-hospital sharing requires explicit `cross_hospital_sharing` consent plus a receiving-hospital request; every shared read is audited on both sides.
5. Withdrawal stops new processing immediately; existing clinical records are retained per retention law (D-04).

## 4. Oman regulatory items requiring confirmation

These are **open items for legal counsel, the Ministry of Health, and each hospital**. They are not conclusions.

| # | Item | Why it matters |
|---|---|---|
| R-1 | Applicability of the Personal Data Protection Law (Royal Decree 6/2022) and its Executive Regulation (Ministerial Decision 34/2024), including permits for processing health data | Health data is treated as a special category requiring additional conditions |
| R-2 | Data residency / cross-border transfer rules for health data, and any MoH or government cloud requirements | Determines hosting (D-01) |
| R-3 | Whether the platform is regulated as a medical device or health software by the competent authority, and under which classification | Affects clinical safety process and approvals |
| R-4 | MoH requirements for telehealth / remote monitoring services and licensing of the operator | |
| R-5 | Clinical record retention periods | Retention and deletion design (D-04) |
| R-6 | Consent form wording and language requirements | Consent module (Phase 2) |
| R-7 | Breach notification obligations and timelines | Incident response plan |
| R-8 | National cybersecurity requirements applicable to healthcare providers' suppliers | Security controls baseline |
| R-9 | Hospital-specific security policies (password, SSO, network, VAPT) | Integration with each hospital |

## 5. Security testing plan
Sprint 1: automated tests for tenant isolation, permission matrix, MFA, token rotation, lockout, audit immutability, log redaction. Phase 4: SAST, dependency scanning, DAST, external penetration test, threat-model review.
