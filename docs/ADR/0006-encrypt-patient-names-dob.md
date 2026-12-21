# ADR-0006: Encrypt patient names and date of birth

- Status: Accepted (2026-12-21, product owner decision D-06)
- Context: Names and DOB were stored in plaintext so they could be searched and sorted. The product owner chose stronger privacy.
- Decision: Encrypt `first_name`, `last_name`, `first_name_ar`, `last_name_ar` and `date_of_birth` with AES-256-GCM (column-bound AAD), as in ADR-0005. For search, store an HMAC blind index of each normalised name word in `patient_search_tokens`, keyed per hospital, and an exact-match `dob_bidx`. Normalisation folds case, Latin accents, Arabic diacritics/tatweel and common Arabic letter variants (أ/إ/آ→ا, ى→ي, ة→ه).
- Consequences: Search matches whole words only (no prefixes or fuzzy matching), DOB matches exactly, and the database orders results by MRN. Token indexes reveal when two patients in the same hospital share a name word to someone holding the database but not the key; per-hospital keying stops cross-hospital linkage. Existing rows are converted by migration 0002, which needs the production keys at migration time.
