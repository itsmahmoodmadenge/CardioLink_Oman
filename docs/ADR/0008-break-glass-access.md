# ADR-0008: Break-glass emergency access

- Status: Accepted (2026-12-21, product owner decision D-15)
- Context: Care-team-only access (ADR-0007) can block a physician who must act on a patient they are not assigned to, for example a patient in the emergency department.
- Decision: Physicians can request a time-limited grant for a patient in their own hospital, identified by id or exact MRN. They must choose a category and write a reason of at least 20 characters. Access lasts at most 4 hours (`CARDIOLINK_BREAK_GLASS_MAX_MINUTES`). The holder can end it early. The reason and review note are encrypted. Every grant and every read during it is audited (`access=break_glass`), without the reason text. Grants stay in the hospital admin's review queue until reviewed. An `inappropriate` outcome ends any remaining access. Nobody can review their own grant.
- Consequences: Urgent access is possible without weakening the default. Nurses cannot use break-glass. Proactive alerts to admins (push/email) arrive with the Phase 2 notifications module; until then the queue is pulled from `GET /break-glass?pending_review=true`.
