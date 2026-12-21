# ADR-0003: Authentication, MFA and sessions

- Status: Accepted (2026-12-21)
- Decision: Argon2id passwords; mandatory TOTP for all clinical/admin roles (first login forces enrollment; production refuses to start with MFA disabled); 15-minute HS256 access JWTs; opaque refresh tokens stored hashed, rotated on use, with reuse detection that revokes all sessions; account state re-checked per request; TOTP replay protection via last-used time-step.
- Consequences: Strong baseline without external IdP. Hospital SSO (OIDC/SAML) and WebAuthn can be added later behind the same token issuance. Move to asymmetric signing when other services verify tokens (D-10).
