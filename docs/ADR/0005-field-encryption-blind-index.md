# ADR-0005: Field-level encryption with blind indexes

- Status: Accepted (2026-12-21)
- Context: National ID, phone and device serial numbers are directly identifying and must be protected even if a DB dump leaks, yet staff must look patients and devices up by exact value and the system must enforce uniqueness.
- Decision: AES-256-GCM per value (random nonce, column name as AAD, leading version byte for key rotation). HMAC-SHA256 blind index with a separate key over a normalised value (upper-case, no spaces/dashes) for exact lookup and unique constraints. Device serial index is keyed per manufacturer. Responses return masked values only.
- Consequences: No partial search on these fields (by design). Names and DOB are not field-encrypted so they remain searchable (D-06). Keys must move to a KMS before production.
