# CardioLink Oman: Software Requirements Specification (SRS)

| Field | Value |
|---|---|
| Version | 0.1 (Draft for review) |
| Date | 2026-12-21 |
| Status | Draft. Requires review by clinical lead, hospital IT/security, and legal/regulatory advisers |
| Scope | Phase 1 to Phase 4 platform; Sprint 1 implements the backend foundation only |

## 1. Introduction

### 1.1 Purpose
This document specifies requirements for CardioLink Oman, a multi-vendor platform for managing information about patients with cardiac implantable electronic devices (CIEDs). It is the reference for engineering, QA, clinical safety review, and security review.

### 1.2 Product scope
CardioLink Oman connects patients, hospitals, physicians and **authorized** device data sources in one system. It is an **information management and clinician-supervised review** tool. It does not program, configure or control implanted devices, and it does not replace manufacturer remote monitoring systems (see `CLINICAL_SAFETY.md`).

Initial population: CRT-D patients. Planned expansion: CRT-P, ICD, pacemaker. Oman-first deployment, GCC expansion later.

Manufacturers planned for: Abbott, Medtronic, Boston Scientific, BIOTRONIK. **No manufacturer integration exists today.** All vendor integrations are `PENDING` until an official, documented, contractually authorized integration is implemented and tested (see `INTEGRATION.md`).

### 1.3 Definitions
| Term | Meaning |
|---|---|
| CIED | Cardiac implantable electronic device (pacemaker, ICD, CRT-P, CRT-D) |
| CRT-D / CRT-P | Cardiac resynchronization therapy defibrillator / pacemaker |
| IDCO | IHE PCD Implantable Device Cardiac Observation profile |
| IDC nomenclature | IEEE 11073-10103 implantable device cardiac terms (`MDC_IDC_*`) |
| Transmission | A data delivery from a source (remote monitor, clinic interrogation, upload) |
| Device report | A structured or document report derived from one interrogation/transmission session |
| Tenant | A hospital. All clinical data is owned by and isolated to one tenant |
| DEMO data | Fictional, synthetic data. Always flagged `is_demo = true` and labelled DEMO in UI |

### 1.4 References
- HL7 FHIR R4 (4.0.1)
- HL7 CardX Cardiac Implantable Electronic Devices (CardX-CIED) FHIR IG, ballot 2025Sep: https://hl7.org/fhir/uv/cardx-cied/2025Sep/
- IHE PCD Technical Framework, IDCO profile
- IEEE 11073-10103 (IDC nomenclature)
- Oman Personal Data Protection Law, Royal Decree 6/2022, and its Executive Regulation (Ministerial Decision 34/2024). Applicability to be confirmed by counsel.

## 2. Overall description

### 2.1 Users and roles
| Role | Description | Data scope |
|---|---|---|
| `platform_admin` | CardioLink operator staff. Manages hospitals, reference data, hospital admins | No access to patient clinical data |
| `hospital_admin` | Hospital administrator / device clinic manager | Own hospital: users, patients, devices |
| `physician` | Electrophysiologist / cardiologist | Patients on their care team, and those patients' devices, reports, reviews |
| `nurse` | Device clinic nurse / cardiac physiologist | Patients on their care team (no sign-off) |
| `patient` | Patient using the mobile app (Phase 2) | Own record only, physician-released content only |

### 2.2 Operating environment
- Backend: Python 3.12+, FastAPI, PostgreSQL 16, containerised.
- Physician dashboard: Next.js + TypeScript (Phase 2), modern browsers.
- Mobile: Flutter, iOS and Android (Phase 2).
- Hosting: to be decided. Data residency in Oman is assumed required until confirmed (see `ROADMAP.md`, open decision D-01).

### 2.3 Constraints
- No real patient data in any non-production environment.
- No unofficial access to manufacturer systems (no scraping, reverse engineering, credential sharing).
- No regulatory approval or clinical certification is claimed.
- Arabic and English required in user-facing apps; right-to-left layout for Arabic.

### 2.4 Assumptions
- Hospitals will provide data via manual upload or structured import until official vendor integrations are contracted.
- Each patient record belongs to exactly one hospital tenant. Cross-hospital sharing requires an explicit, audited, consented workflow (future).

## 3. Functional requirements

Priority: **M** must, **S** should, **C** could. Phase in brackets.

### 3.1 Authentication and sessions (FR-AUTH)
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-AUTH-01 | Users authenticate with email and password; passwords hashed with Argon2id | M | 1 |
| FR-AUTH-02 | Clinical and admin accounts must use TOTP MFA when `MFA_ENFORCED=true` (default in production) | M | 1 |
| FR-AUTH-03 | Short-lived access tokens (15 min) and rotating refresh tokens stored only as hashes | M | 1 |
| FR-AUTH-04 | Logout revokes the refresh session | M | 1 |
| FR-AUTH-05 | Account lockout after repeated failed logins; login rate limited per IP and per account | M | 1 |
| FR-AUTH-06 | All authentication events are audit logged | M | 1 |
| FR-AUTH-07 | Password reset via verified channel | S | 2 |
| FR-AUTH-08 | Hospital SSO (OIDC/SAML) | C | 4 |

### 3.2 Users and roles (FR-USR)
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-USR-01 | Platform admin creates hospital admins for a hospital | M | 1 |
| FR-USR-02 | Hospital admin creates and deactivates physician/nurse accounts in own hospital only | M | 1 |
| FR-USR-03 | Role-based permissions enforced server side on every endpoint | M | 1 |
| FR-USR-04 | Users can read their own profile | M | 1 |

### 3.3 Hospitals (FR-HOS)
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-HOS-01 | Platform admin creates, lists, updates hospitals (bilingual names, code, governorate) | M | 1 |
| FR-HOS-02 | Hospital users can read only their own hospital | M | 1 |

### 3.4 Patients (FR-PAT)
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-PAT-01 | Register a patient in own hospital with MRN (unique per hospital), names (EN/AR), DOB, sex, optional national ID | M | 1 |
| FR-PAT-02 | National ID encrypted at rest; exact-match lookup via keyed blind index; duplicates rejected per hospital | M | 1 |
| FR-PAT-03 | Search patients by partial MRN, whole name words (EN/AR), exact national ID or exact DOB, within the caller's accessible patients, paginated | M | 1 |
| FR-PAT-04 | Manage each patient's care team (physicians and nurses). Physicians and nurses can access only patients on their care team; hospital admins access the whole hospital registry | M | 1 |
| FR-PAT-05 | Every read and write of a patient record is audit logged | M | 1 |
| FR-PAT-06 | Patient consents recorded (remote monitoring, data sharing, app access) | M | 2 |

### 3.5 Devices (FR-DEV)
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-DEV-01 | Reference catalogue of manufacturers and device models (platform admin managed) | M | 1 |
| FR-DEV-02 | Register a device (generator or lead) with model, serial number (encrypted + blind index), implant date | M | 1 |
| FR-DEV-03 | Link device to patient; record explant; a patient has at most one active generator | M | 1 |
| FR-DEV-04 | Device serial number unique per manufacturer platform-wide (via blind index) | M | 1 |
| FR-DEV-05 | Device monitoring connection status recorded separately from clinical status | M | 2 |

### 3.6 Reports, measurements, events (FR-REP), Phase 2 to 3
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-REP-01 | Secure PDF upload with type, size and content validation; stored outside DB | M | 2 |
| FR-REP-02 | Structured CSV/JSON import into canonical model with validation and a human verification step | M | 2 |
| FR-REP-03 | Synthetic report generator, all output flagged DEMO | M | 2 |
| FR-REP-04 | Preserve vendor codes, units, source timestamps, receipt timestamps and provenance | M | 2 |
| FR-REP-05 | Duplicate reports detected by external ID and content hash; duplicates are not double-counted | M | 2 |
| FR-REP-06 | Battery, lead impedance, sensing, threshold, pacing %, arrhythmia episodes displayed with source units | M | 2 |

### 3.7 Review workflow (FR-REV), Phase 3
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-REV-01 | Report states: `received → pending_review → in_review → reviewed → released_to_patient` | M | 3 |
| FR-REV-02 | Only physicians sign off; sign-off is immutable and audit logged | M | 3 |
| FR-REV-03 | Patients see only physician-released content | M | 3 |
| FR-REV-04 | Clinical notes attached to reviews | M | 3 |

### 3.8 Alerts, appointments, notifications
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-ALR-01 | Alert rules only from clinician-approved specifications, versioned | M | 3 |
| FR-APT-01 | Follow-up scheduling for patients | M | 2 |
| FR-NOT-01 | Push/in-app notifications without PHI in push payload | M | 2 |

### 3.9 Patient mobile app (FR-MOB), Phase 2
Must show, as four separate concepts, never merged into one "healthy" indicator:
1. **Connection status**: whether the monitoring link has transmitted recently.
2. **Data availability**: last successful transmission time.
3. **Clinical assessment**: only physician-released text.
4. **Pending review**: data received, not yet reviewed.

The app must never display "Device is healthy" or equivalent derived from connectivity.

### 3.10 Audit (FR-AUD)
| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-AUD-01 | Append-only audit log (DB-enforced) of auth events, PHI reads and writes, permission denials | M | 1 |
| FR-AUD-02 | Audit entries contain actor, action, resource type/id, hospital, IP, request id, outcome; never PHI values | M | 1 |
| FR-AUD-03 | Hospital admins can query their hospital's audit log | S | 2 |

## 4. Non-functional requirements
| ID | Requirement |
|---|---|
| NFR-SEC-01 | TLS 1.2+ for all traffic; HSTS on public endpoints |
| NFR-SEC-02 | Encryption at rest (disk/volume) plus field-level encryption for patient names, DOB, national ID, phone and device serial |
| NFR-SEC-03 | No PHI in application logs; enforced by log redaction and tests |
| NFR-SEC-04 | Hospital tenant isolation enforced in the service layer; PostgreSQL row-level security as second layer (Phase 4) |
| NFR-PRF-01 | p95 API latency < 300 ms for registry reads at 10k patients |
| NFR-AVL-01 | 99.5% target availability; RPO 15 min, RTO 4 h (to be confirmed with hospitals) |
| NFR-I18N-01 | Arabic and English, RTL support, bilingual names stored for patients and hospitals |
| NFR-ACC-01 | WCAG 2.1 AA for dashboard and app |
| NFR-MNT-01 | Typed code (mypy), lint (ruff), automated tests on every change |
| NFR-OBS-01 | Structured JSON logs with request IDs; health and readiness endpoints |

## 5. Out of scope
Device programming, therapy control, autonomous diagnosis, emergency response, billing, and any manufacturer integration that is not officially authorized.

## 6. Acceptance for Sprint 1
See `docs/SPRINT1.md`.
