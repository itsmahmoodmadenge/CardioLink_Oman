# CardioLink Oman: API Specification

Base path `/api/v1`. The live, authoritative contract is the generated OpenAPI document at `/api/v1/openapi.json` (Swagger UI at `/docs`, ReDoc at `/redoc`). This file summarises it and records conventions and the Phase 2/3 plan.

## 1. Conventions
- JSON over HTTPS. `Authorization: Bearer <access_token>` on all endpoints except login/MFA/refresh and ops probes.
- Errors: RFC 9457 `application/problem+json` with `type, title, status, detail, code, request_id`. Validation errors add `errors[]` with `loc`, `msg`, `type` (submitted values are never echoed).
- Another hospital's resource returns **404**. Missing permission returns **403** and is audited.
- Pagination: `limit` + `offset`; registry search returns `{items,total,limit,offset}`.
- Every response carries `X-Request-ID`; send your own to correlate.
- Sensitive identifiers are never returned in full: `national_id_masked`, `serial_number_masked`.

## 2. Sprint 1 endpoints (implemented and tested)

### Authentication
| Method | Path | Who | Notes |
|---|---|---|---|
| POST | /auth/login | anyone | `{email,password}` → `{status, tokens?, mfa_token?}`; status is `authenticated`, `mfa_required` or `mfa_enrollment_required` |
| POST | /auth/mfa/enroll | holder of enrollment `mfa_token` | → `{secret, otpauth_uri}` for authenticator app |
| POST | /auth/mfa/verify | holder of `mfa_token` | `{mfa_token, code}` → token pair; completes enrollment if pending |
| POST | /auth/refresh | anyone with refresh token | rotates; reuse of an old token revokes all sessions |
| POST | /auth/logout | authenticated | revokes the given refresh session |
| GET | /auth/me | authenticated | own profile |
| POST | /auth/password | authenticated | `{current_password,new_password}`; revokes all refresh sessions |

### Users
| Method | Path | Permission | Notes |
|---|---|---|---|
| POST | /users | platform_admin → hospital_admin; hospital_admin → physician/nurse | hospital admins always create in their own hospital |
| GET | /users | user:read | own hospital only (platform admin: all, filter `hospital_id`) |
| GET | /users/{id} | user:read | |
| POST | /users/{id}/deactivate | user:deactivate | revokes sessions immediately |

### Hospitals
| Method | Path | Permission |
|---|---|---|
| POST | /hospitals | hospital:create (platform admin) |
| GET | /hospitals | platform admin: all; others: own |
| GET | /hospitals/{id} | as above |
| PATCH | /hospitals/{id} | hospital:update (platform admin) |

### Patients
| Method | Path | Permission | Notes |
|---|---|---|---|
| POST | /patients | patient:create | registers in caller's hospital |
| GET | /patients?q=&national_id=&date_of_birth=&limit=&offset= | patient:read | `q`: partial MRN, or whole name words (EN/AR, all must match); `national_id`, `date_of_birth`: exact. Staff only see their care-team patients |
| GET | /patients/{id} | patient:read | audited read |
| PATCH | /patients/{id} | patient:update | |
| POST | /patients/{id}/care-team | patient:manage_care_team | `{staff_user_id,is_primary}`; physician or nurse in this hospital; primary must be a physician |
| DELETE | /patients/{id}/care-team/{staff_user_id} | patient:manage_care_team | removes access immediately |
| GET | /patients/{id}/devices | device:read | |

### Device catalogue and devices
| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | /manufacturers | catalog:read | |
| POST | /manufacturers | catalog:manage | |
| GET | /device-models?manufacturer_id=&device_type= | catalog:read | |
| POST | /device-models | catalog:manage | |
| POST | /devices | device:create | `{device_model_id, serial_number, patient_id?, implant_date?, lead_position?}` |
| GET | /devices?patient_id=&serial_number=&status= | device:read | |
| GET | /devices/{id} | device:read | |
| POST | /devices/{id}/assign | device:update | link unassigned device to patient |
| POST | /devices/{id}/explant | device:update | `{explant_date, status}` |

### Emergency access (break-glass)
| Method | Path | Permission | Notes |
|---|---|---|---|
| POST | /break-glass | break_glass:request (physician) | `{patient_id \| mrn, reason_category, reason (≥20 chars), duration_minutes ≤240}` |
| GET | /break-glass?pending_review= | physician (own) or hospital admin (all) | admin review queue with `pending_review=true` |
| POST | /break-glass/{id}/end | holder | ends access early |
| POST | /break-glass/{id}/review | break_glass:review (hospital admin) | `{outcome: appropriate\|inappropriate, note}`; inappropriate ends access; cannot review own |

### Audit and ops
| Method | Path | Permission |
|---|---|---|
| GET | /audit-logs?action=&resource_id=&since=&limit= | audit:read_own_hospital (hospital admin) |
| GET | /health, /ready | none (outside `/api/v1`) |

## 3. Role × permission matrix (Sprint 1)

| Permission | platform_admin | hospital_admin | physician | nurse |
|---|:-:|:-:|:-:|:-:|
| hospital create/update/read all | ✓ | | | |
| hospital read own | | ✓ | ✓ | ✓ |
| create hospital admin | ✓ | | | |
| create physician/nurse | | ✓ | | |
| user read / deactivate | ✓/✓ | ✓/✓ | ✓/ | |
| patient create/read/update | | ✓ (whole hospital) | ✓ (care team only) | ✓ (care team only) |
| manage care team | | ✓ | ✓ (own patients) | |
| catalogue read / manage | ✓/✓ | ✓/ | ✓/ | ✓/ |
| device create/read/update | | ✓ (whole hospital) | ✓ (care-team patients + unassigned stock) | ✓ (same) |
| audit read (own hospital) | | ✓ | | |
| break-glass request / review | | / ✓ | ✓ / | |

Matrix is code in `backend/app/core/permissions.py`; care-team scoping is in `patients/service.py` (`access_clause`).

## 4. Planned endpoints (not implemented)

| Phase | Endpoints |
|---|---|
| 2 | `POST /reports/upload` (PDF, multipart, AV scan, size/type checks), `POST /reports/import` (CSV/JSON, dry-run + validate), `POST /reports/synthetic` (DEMO only), `GET /reports`, `GET /reports/{id}`, `GET /devices/{id}/measurements`, `GET /devices/{id}/events`, consents, appointments, notifications |
| 2 | Patient app: `GET /me/patient`, `GET /me/devices` (returns `connection_status`, `last_transmission_at`, `clinical_assessment` (released only), `pending_review` as separate fields) |
| 3 | Review workflow: `POST /reports/{id}/reviews`, `POST /reviews/{id}/sign`, `POST /reviews/{id}/release`; `GET /integrations`, adapter capability discovery |
| 3 | FHIR R4 read façade aligned to CardX-CIED profiles (read-only, evaluation) |
