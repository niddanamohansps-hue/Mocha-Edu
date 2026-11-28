# Authentication and Authorization Flow

## Login

```mermaid
sequenceDiagram
  participant U as User
  participant F as tenant_frontend
  participant A as /api/auth/login/
  participant B as TenantUsernameBackend + LoginView
  participant DB as public + current tenant schema
  U->>F: tenant-local username + password
  F->>A: POST, credentials enabled
  A->>B: host has already selected tenant
  B->>DB: resolve tenant Profile/UserRole then global User
  B->>B: check password and account active/membership
  B-->>F: access_token + refresh_token HttpOnly cookies
  F->>A: GET /api/auth/me/
  A-->>F: user, roles, active role, permission codenames
```

The relevant implementation is `backend/accounts/backends.py`, `accounts/views.py`, `accounts/authentication.py`, `accounts/tenant_access.py`, and `accounts/utils/jwt_cookies.py`. The global `User.username` is unique; tenant-local profile identity supports school-context login. The JWT authenticates a global UUID user, while membership authorization prevents a token from one tenant being usable in another unrelated school.

## Refresh and logout

The access lifetime defaults to 15 minutes, refresh to one day (`SIMPLE_JWT` in settings). `tenant_frontend/src/lib/axios.ts` retries one 401 after POST `/auth/refresh/`, coalescing concurrent refresh requests through a queue. Refresh reads the refresh cookie and sets a new access cookie. Logout clears cookies and uses Simple JWT blacklist support according to the account view. Password reset also blacklists refresh tokens after a successful reset. Token storage is HttpOnly cookies, not localStorage; the frontend stores only UI state such as active role in localStorage.

## Authorization layers

1. Hostname-to-tenant resolution chooses a schema.
2. Cookie JWT authentication obtains the global user and checks tenant membership.
3. DRF default `IsTenantMember` requires an authenticated current tenant user unless a view overrides it.
4. Endpoint-level `HasPermission`/other permissions check the tenant role grants; owners and platform superusers have broad bypasses.
5. View querysets and object-level checks must still constrain records to the active tenant and, where relevant, the parent/teacher's linked students. Schema separation does not replace object authorization inside one school.

## Account and signup workflows

Public platform signup is handled by `frontend` and shared `/api/payments/` and `/api/billing/` endpoints. Successful payment/reconciliation provisions the organization/subscription and tenant identity. Tenant-side credential distribution/activation flows are visible under tenant student, parent, and staff portal access pages/hooks; the server stores global User credentials and uses tenant profiles/roles as membership bridges. Password change/reset endpoints validate Django password policy and reset tokens are time-limited. Forgot-password returns a generic response to reduce address enumeration.

## Browser security properties

Cookie helpers set HttpOnly, `SameSite=Lax`, and `Secure` according to `COOKIE_SECURE` (defaults true with `DEBUG=False`). `CSRF_COOKIE_HTTPONLY` is true; Django CSRF middleware is enabled. **Review item:** `JWTCookieAuthentication` subclasses `JWTAuthentication` and does not visibly call DRF's CSRF enforcement. Because access JWTs are ambient cookies, explicitly verify that unsafe authenticated requests enforce CSRF tokens/origin checks in the effective deployment and across sibling tenant subdomains. CORS is not a general CSRF defense.

## Frontend route protection

`tenant_frontend/src/proxy.ts` checks hostname/subdomain shape and redirects bare localhost; it is not the authorization boundary. Dashboard layouts/providers and permissions hide or redirect UI based on `/auth/me/` and permission data, but the API must independently authorize every request. React Query providers/hooks cache API state; on a failed refresh the Axios interceptor clears active role and navigates to login except on public-flow paths.
