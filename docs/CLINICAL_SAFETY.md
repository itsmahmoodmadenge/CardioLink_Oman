# CardioLink Oman: Clinical Safety

Version 0.1 · 2026-12-21. Requires sign-off by a named clinical safety lead (open decision D-03).

## 1. Intended use (draft)
CardioLink Oman is an information management system that collects, organises and displays information about patients' cardiac implantable electronic devices, for review by qualified clinicians. Clinical decisions remain with clinicians using the manufacturer's own systems and clinical judgement.

## 2. The system must not
- Program, configure or interrogate implanted devices.
- Change pacing or detection settings, or deliver or control therapy.
- Replace manufacturer remote monitoring systems or their alerting.
- Diagnose patients or make autonomous clinical decisions.
- Guarantee device function or safety.
- Act as an emergency service. Patient-facing screens show local emergency guidance (Oman emergency number to be confirmed by the hospital).

## 3. Patient-facing information rules
The patient app shows four separate items, each with its own label and timestamp:

| Item | Source | Example wording (EN) |
|---|---|---|
| Connection status | Transmission metadata | "Your monitor last sent data on 12 Dec 2026" |
| Data availability | Latest report received | "New data received, awaiting review" |
| Clinical assessment | Physician-released review only | Physician's released summary text |
| Pending review | Report status | "Your care team has not reviewed this yet" |

Never show "Device is healthy", "All good", green ticks or similar based on connectivity or data arrival. A missing transmission is shown as missing, not as a problem diagnosis.

## 4. Alerts
- Only alert rules defined in a clinician-approved specification, versioned, with the approver recorded.
- The platform does not suppress or reinterpret manufacturer alerts.
- Each rule has documented rationale, thresholds with units and source, target recipient, and a test case.

## 5. Hazard log (initial)

| ID | Hazard | Cause | Mitigation | Status |
|---|---|---|---|---|
| H-01 | Data attributed to the wrong patient | Wrong device-patient link; serial typo | Serial uniqueness per manufacturer; one active generator per patient; masked serial confirmation in UI; audit | Partly mitigated (Sprint 1) |
| H-02 | Clinician sees another hospital's patient | Tenant isolation bug | Service-level scoping, 404s, automated isolation tests; RLS in Phase 4 | Mitigated (Sprint 1), RLS pending |
| H-03 | Patient falsely reassured | UI conflates connectivity with health | Four-concept display rule (§3); content review | Design control, Phase 2 |
| H-04 | Values from different vendors compared incorrectly | Name-based equivalence | Verbatim storage; reviewed mappings only; source shown in UI | Design control, Phase 2/3 |
| H-05 | Delayed review of urgent data | Platform used instead of manufacturer alerts | Intended-use statement; training; no claim of alert coverage | Open |
| H-06 | Duplicate reports double-count events | Re-import | Unique constraints on external ID and content hash | Constraints in place |
| H-07 | Synthetic data mistaken for real | DEMO data in a real environment | `is_demo` everywhere; seed refuses production; DEMO banner | Mitigated in backend |
| H-08 | Wrong unit interpretation | Unit conversion | Keep source unit; exact UCUM conversions only | Design control |
| H-09 | Stale data shown as current | Missing timestamps | Source and receipt timestamps always displayed | Design control |
| H-10 | Clinician cannot reach a patient's record in an urgent situation | Care-team-only access (D-08) | Break-glass access for physicians by patient id or exact MRN, up to 4 hours (D-15, ADR-0008) | Mitigated |
| H-11 | Wrong patient selected because name search is whole-word only | Encrypted names (D-06) | Show MRN, DOB and masked national ID in results; search by MRN or exact national ID | Design control |

## 6. AI module (roadmap only)
- An interface for decision **support** only: trend summaries, data-quality flags, prioritisation suggestions, each shown with its basis and marked as non-diagnostic.
- No autonomous actions, no patient-facing AI output.
- Developed on synthetic data first. Before any real data: ethics/regulatory approval, data protection assessment, a clinical validation protocol with pre-registered performance criteria, bias analysis, and a clinician-in-the-loop evaluation.
