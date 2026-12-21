# ADR-0007: Care-team-based access for clinicians

- Status: Accepted (2026-12-21, product owner decision D-08)
- Decision: Physicians and nurses can access a patient only while they are on that patient's care team (`patient_doctors`, now holding physicians and nurses with `care_role`). Hospital admins keep whole-hospital access to manage the registry and care teams. Physicians on the care team and hospital admins can add or remove members; nurses cannot. A clinician who registers a patient is added automatically (physicians as primary when none exists). Devices follow their patient; unassigned stock devices have no PHI and stay visible to hospital staff. Everything else returns 404.
- Consequences: Less incidental access, at the cost of an access gap in urgent situations. Break-glass access (D-15) and whether admins need full clinical access (D-16) are open.
