# CardioLink Oman: Database Design

PostgreSQL 16 · migration `backend/alembic/versions/0001_initial_schema.py` · models in `backend/app/models/`

## 1. Conventions
- UUID v4 primary keys on every table (`audit_logs` also has a monotonic `seq` identity for ordering).
- All timestamps `timestamptz`, written in UTC. `created_at` / `updated_at` on mutable tables.
- Named constraints via a naming convention (`uq_*`, `fk_*`, `ck_*`, `ix_*`).
- Enumerations stored as VARCHAR with CHECK constraints (ADR-0004).
- `is_demo` on every row that can hold clinical or catalogue data. DEMO rows must be visibly labelled in every UI.
- `ON DELETE RESTRICT` for clinical relationships. Clinical records are deactivated, not deleted.
- Encrypted columns end in `_enc` (bytea, AES-256-GCM). Blind indexes end in `_bidx` (HMAC-SHA256 hex).

## 2. ERD

```mermaid
erDiagram
  hospitals ||--o{ users : employs
  hospitals ||--o{ patients : owns
  hospitals ||--o{ devices : owns
  hospitals ||--o{ integration_connections : configures
  users ||--o{ user_sessions : has
  users ||--o| patients : "patient login (Phase 2)"
  patients ||--o{ patient_doctors : "care team"
  users ||--o{ patient_doctors : "staff member"
  patients ||--o{ patient_search_tokens : "name index"
  patients ||--o{ break_glass_grants : "emergency access"
  users ||--o{ break_glass_grants : "requested by"
  manufacturers ||--o{ device_models : makes
  device_models ||--o{ devices : "instance of"
  manufacturers ||--o{ devices : "serial namespace"
  patients ||--o{ devices : "implanted with"
  devices ||--o{ transmissions : sends
  integration_connections ||--o{ transmissions : "delivered via"
  transmissions ||--o{ device_reports : contains
  devices ||--o{ device_reports : "reported on"
  patients ||--o{ device_reports : about
  device_reports ||--o{ device_measurements : includes
  device_reports ||--o{ device_events : includes
  device_reports ||--o{ report_reviews : "reviewed in"
  users ||--o{ report_reviews : signs
  patients ||--o{ consents : gives
  patients ||--o{ appointments : attends

  hospitals { uuid id PK
    string code UK
    string name_en
    string name_ar
    string governorate
    bool is_demo }
  users { uuid id PK
    uuid hospital_id FK "null only for platform_admin"
    string email UK
    string password_hash "argon2id"
    string role "CHECK"
    bool mfa_enabled
    bytea totp_secret_enc
    bigint totp_last_step }
  user_sessions { uuid id PK
    uuid user_id FK
    string refresh_token_hash UK "sha256"
    timestamptz expires_at
    timestamptz revoked_at }
  patients { uuid id PK
    uuid hospital_id FK
    string mrn "UK with hospital_id"
    bytea first_name_enc
    bytea last_name_enc
    bytea date_of_birth_enc
    string dob_bidx
    bytea national_id_enc
    string national_id_bidx "UK with hospital_id" }
  patient_search_tokens { uuid patient_id PK
    string token_bidx PK
    uuid hospital_id FK }
  patient_doctors { uuid id PK
    uuid patient_id FK
    uuid staff_user_id FK
    string care_role "physician or nurse"
    bool is_primary "partial UK, physicians only" }
  manufacturers { uuid id PK
    string code UK
    string name }
  device_models { uuid id PK
    uuid manufacturer_id FK
    string model_number "UK with manufacturer"
    string device_type "CHECK" }
  devices { uuid id PK
    uuid hospital_id FK
    uuid patient_id FK
    uuid device_model_id FK
    uuid manufacturer_id FK
    bool is_generator
    bytea serial_number_enc
    string serial_number_bidx "UK with manufacturer"
    string status "partial UK: 1 active generator per patient" }
  transmissions { uuid id PK
    uuid device_id FK
    string source_type
    string external_transmission_id "UK with source"
    timestamptz source_timestamp
    timestamptz received_at }
  device_reports { uuid id PK
    uuid device_id FK
    uuid patient_id FK
    string external_report_id "UK with manufacturer"
    string content_sha256 "UK with hospital"
    string status "workflow CHECK"
    timestamptz source_timestamp
    timestamptz received_at }
  device_measurements { uuid id PK
    uuid report_id FK
    string source_code_system
    string source_code
    string source_value
    string source_unit
    string canonical_code "nullable"
    numeric value_numeric
    string unit_ucum }
  device_events { uuid id PK
    uuid report_id FK
    string source_event_type
    string canonical_event_type "nullable"
    timestamptz started_at }
  report_reviews { uuid id PK
    uuid report_id FK
    uuid reviewer_id FK
    bytea clinical_note_enc
    bool released_to_patient
    timestamptz signed_at }
  consents { uuid id PK
    uuid patient_id FK
    string consent_type "CHECK"
    string status "CHECK"
    string policy_version }
  appointments { uuid id PK
    uuid patient_id FK
    timestamptz scheduled_at
    string status "CHECK" }
  integration_connections { uuid id PK
    uuid hospital_id FK
    uuid manufacturer_id FK
    string status "pending|mock|authorized_testing|active|suspended"
    string authorization_ref
    string credentials_secret_ref "name only, never the secret" }
  audit_logs { uuid id PK
    bigint seq UK
    timestamptz occurred_at
    uuid actor_user_id
    uuid hospital_id
    string action
    string resource_type
    string resource_id
    string outcome
    jsonb details "no PHI values" }
```

## 3. Table notes

| Table | Purpose | Key constraints / indexes | API in |
|---|---|---|---|
| hospitals | Tenant | `code` unique | Sprint 1 |
| users | All accounts | email unique; CHECK role; CHECK platform_admin ⇔ no hospital | Sprint 1 |
| user_sessions | Refresh sessions (added beyond the brief's table list; required for revocable refresh tokens) | token hash unique | Sprint 1 |
| patients | Patient registry; names and DOB encrypted (migration 0002) | (hospital, mrn) unique; (hospital, national_id_bidx) unique; (hospital, dob_bidx) index | Sprint 1 |
| patient_search_tokens | Blind index of each normalised name word, per hospital | PK (patient, token); index (hospital, token) | Sprint 1 |
| patient_doctors | Care team (physicians and nurses); drives staff access (D-08) | (patient, staff) unique; one primary per patient; primary must be a physician | Sprint 1 |
| manufacturers | Catalogue | code unique | Sprint 1 |
| device_models | Catalogue | (manufacturer, model_number) unique | Sprint 1 |
| devices | Generators and leads | (manufacturer, serial_bidx) unique; partial unique: one active generator per patient; CHECK explant ≥ implant | Sprint 1 |
| transmissions | Each delivery from a source | (source_type, source_system, external id) unique | Phase 2 |
| device_reports | One interrogation/session | (manufacturer, external_report_id) unique; (hospital, content_sha256) unique | Phase 2 |
| device_measurements | Observations, verbatim + canonical | index (device, canonical_code, measured_at) for trends | Phase 2 |
| device_events | Arrhythmia/therapy/alert episodes | (device, source_system, external_event_id) unique | Phase 2 |
| report_reviews | Clinician review and sign-off | | Phase 3 |
| consents | Versioned consent records | index (patient, type) | Phase 2 |
| appointments | Follow-ups | index (hospital, scheduled_at) | Phase 2 |
| integration_connections | Per hospital × manufacturer × source type | unique scope; CHECK status | Phase 3 |
| break_glass_grants | Emergency access grants (reason encrypted, expiry, review outcome) | partial index: review queue per hospital; index (user, patient, expires_at) | Sprint 1 |
| audit_logs | Append-only audit | triggers block UPDATE/DELETE/TRUNCATE; no FKs so history survives | Sprint 1 |

## 4. Duplicate report handling (Phase 2 design, constraints in place now)
1. Compute SHA-256 of the canonicalised payload (or PDF bytes).
2. If `(manufacturer_id, external_report_id)` or `(hospital_id, content_sha256)` already exists, do not insert a second report. Record a new `transmissions` row pointing at the existing report and mark it `duplicate`.
3. Same external ID with **different** content is a conflict: hold it in `needs_validation` for a human, never overwrite silently.

## 5. Data retention and deletion
Retention periods for clinical records in Oman must be confirmed (D-04). Until then: no hard deletes of clinical data via the API; deactivate instead.

## 6. Database roles
- **Owner** (`cardiolink`): owns the schema; used only for migrations (`CARDIOLINK_MIGRATION_DATABASE_URL`).
- **Runtime** (`cardiolink_app`): created once by an admin with `infrastructure/sql/create_app_role.sql`. After every migration run `python -m app.db_grants` (`CARDIOLINK_APP_DB_ROLE`), which grants row access only: no DDL, no TRUNCATE, `SELECT/INSERT` only on `audit_logs`, read-only `alembic_version`. Tested in `test_db_roles.py`.
- docker-compose already runs the API as `cardiolink_app`. A single role still works for quick local dev.
