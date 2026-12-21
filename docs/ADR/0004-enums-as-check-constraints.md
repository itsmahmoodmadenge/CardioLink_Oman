# ADR-0004: Enumerations as VARCHAR + CHECK

- Status: Accepted (2026-12-21)
- Context: Native PostgreSQL enums are awkward to change in migrations (values cannot be removed, adding needs special handling).
- Decision: Store enumerations as VARCHAR with named CHECK constraints generated from Python `StrEnum`s (`app/models/enums.py`).
- Consequences: Changing a value set is a simple constraint swap in a migration. Validation also happens in Pydantic schemas.
