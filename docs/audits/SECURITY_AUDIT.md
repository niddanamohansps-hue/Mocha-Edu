# Security Audit (Source Review)

## Scope and rating

Read-only source review of checked-in settings, routing, auth helpers, cookie helpers, tenant access, RBAC, subscription middleware, Sentry scrubbing, Nginx/private media rules, and selected app/API maps. No penetration test, live deployment inspection, dependency scan, database inspection, or test run was performed. Ratings indicate source-review concern, not confirmed exploitability in a specific deployment. No secret values are included.

## Findings

### Medium — Cookie JWT unsafe-method CSRF enforcement is not evident

- **Files/functions:** `backend/accounts/authentication.py:7–23`, `JWTCookieAuthentication.authenticate`; `backend/config/settings.py:151–169` middleware includes CSRF middleware; `backend/accounts/utils/jwt_cookies.py` cookie setters.
- **Problem:** Authentication reads JWT from an ambient cookie using Simple JWT `JWTAuthentication`; this class does not ordinarily enforce Django CSRF checks. The cookie is `SameSite=Lax`, which reduces cross-site POST exposure but does not establish the intended per-request CSRF contract, particularly with sibling tenant subdomains considered same-site.
- **Impact:** A malicious same-site origin or compromised sibling subdomain may induce an authenticated state-changing request if browser/cookie/deployment conditions allow it.
- **Reproduction scenario:** As a test tenant user, host attacker-controlled HTML on a sibling subdomain and submit a cross-origin form to a state-changing endpoint; establish whether the browser sends the auth cookie and whether the API accepts the request without a CSRF token.
- **Recommendation:** Add explicit CSRF validation to cookie JWT authentication for unsafe methods, or use a non-ambient bearer transport with a deliberate XSS/CSRF tradeoff. Validate Origin/Referer and cookie scope across tenant domains; add regression coverage.

### Low — Account existence checking intentionally returns identity existence

- **Files/functions:** `backend/accounts/views.py`, `VerifyAccountView.post`; route `/api/auth/verify-account/` (`backend/accounts/urls.py:18`).
- **Problem:** The public response reports whether email/username exists and, when supplied, whether an existing email's password matches. Endpoint is throttled but still an account enumeration interface.
- **Impact:** Attackers can confirm registered accounts and potentially use password validity as a probe, raising targeted phishing/credential stuffing risk.
- **Reproduction scenario:** Repeatedly POST guessed emails/usernames and compare `email_exists`, `username_exists`, and `valid_password` response fields.
- **Recommendation:** Reassess necessity; avoid password verification on a public endpoint, return less discriminating results, apply abuse monitoring and proxy-aware throttling. If it is a required onboarding UX, preserve strict rate limits and avoid reporting `valid_password`.

### Low — Legacy plaintext fallback can return stored credential-like data

- **Files/functions:** `backend/accounts/utils/crypto.py:38 onward`, `decrypt_secret`.
- **Problem:** Any value that is not a valid Fernet token is returned unchanged and logged as legacy plaintext. This may be intentional compatibility, but it means a row written in plaintext stays plaintext at read time.
- **Impact:** If a credential-like field contains old plaintext, any authorized path that displays it can expose it; key rotation/decryption failures are also indistinguishable from legacy values.
- **Reproduction scenario:** Seed a legacy plaintext value and follow the production UI/API path that decrypts the field; confirm exposure and log behavior.
- **Recommendation:** Inventory/migrate legacy values, version ciphertext explicitly, reject malformed ciphertext after migration, and ensure serializers only reveal temporary credentials to the intended authorized user.

### Informational — Throttling depends on trusted proxy configuration

- **Files/settings:** `backend/config/settings.py` scoped throttle rates and comments for `online_payment_verify`/signup payment; Nginx forwards X-Forwarded-For.
- **Problem:** DRF source comments explicitly note that `NUM_PROXIES` must match the production proxy chain or a caller-supplied `X-Forwarded-For` can affect throttle client identity. The inspected Compose config does not establish `NUM_PROXIES`.
- **Impact:** Rate limits can be evaded or shared incorrectly if forwarded headers are trusted inconsistently.
- **Reproduction scenario:** In a staging deployment, vary X-Forwarded-For through the edge and observe DRF throttle buckets.
- **Recommendation:** Configure DRF proxy count for the actual trusted chain and strip/overwrite client-supplied forwarding headers at the edge.

### Informational — Private media controls are defense in depth; verify all upload paths

- **Files:** `backend/config/urls.py` `protected_media_serve`; `deploy/nginx/conf.d/schoolsansar.conf` private media regex and internal alias; app-specific download views.
- **Observation:** Named private prefixes are denied from direct URLs at both Django and Nginx, and an internal alias supports authorized X-Accel delivery. Public uploads are served directly. A new private FileField path not on the deny list could accidentally be exposed if routed through public media.
- **Impact:** Potential disclosure of admissions, staff, student work, receipts, resumes or other personal files if upload storage path classification drifts.
- **Recommendation:** Centralize private storage roots and add tests that every sensitive upload path is inaccessible directly and accessible only through object-authorized API endpoints.

## Controls observed

- Production refuses to start without `FIELD_ENCRYPTION_KEY` and certificate integrity keys; cookie Secure defaults on outside debug; JWT access/refresh lifetimes are short; sensitive public/auth endpoints have scoped throttles.
- `IsTenantMember` ties authenticated global identity to current tenant profile/role; RBAC uses tenant roles; default DRF permission is tenant membership.
- Django CSRF middleware, secure/referrer/content-type/frame settings, host allow-list and CORS allow-list are configured. Effective CSRF handling for cookie JWT still needs the finding above resolved.
- Password reset responses avoid account enumeration, reset link lifetime is configured, password reset invalidates refresh tokens, and login uses active account checks (inspect `accounts/views.py`).
- Sentry is off without DSN and scrubs request bodies/cookies/user identity and secret-like header fields (`config/monitoring.py`).
- Migration command wrapper (`config/migration_gate.py`) checks explicit scope and DB identity before apply; deployment docs say not to auto-run migrations by default.
- Payment secrets are environment supplied; root phase audit notes prior eSewa fail-closed changes. Verify those current protections in `payments/utils.py` and provider code before release.

## Not established by this review

No confirmed SQL injection finding was established from the reviewed code; ORM is the dominant pattern, but raw SQL across the full repository was not exhaustively audited. XSS and object-level IDOR safety are endpoint-specific; schema isolation cannot prevent same-school object IDOR. No live secrets were printed. The presence of `.env.production.example` is not evidence of committed production credentials. The repository does not include the live server environment, domain/DNS, TLS certificate state, PostgreSQL grants, Redis ACL/network exposure, or production Nginx overrides, so those cannot be validated.
