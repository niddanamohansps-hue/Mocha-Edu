# Frontend Architecture

## Applications

There are two independent Next.js App Router applications. Both use Next.js 16, React 19, TypeScript, Axios, TanStack React Query/Table, React Hook Form/Zod, Radix UI and Tailwind. They have separate package manifests, Dockerfiles and route trees; they are not one app selected by a React Router configuration.

| App | Purpose | Primary routes |
|---|---|---|
| `frontend/` | Platform landing/marketing and school signup/payment onboarding | `/`, `/get-started`, `/payment-success` |
| `tenant_frontend/` | Tenant-specific school dashboard plus public admissions, careers and verification experiences | `/login`, `/dashboard/**`, `/admissions/**`, `/verify/**`, public career/payment pages |

## Entry points and rendering

Next App Router entry points are `src/app/layout.tsx` and `src/app/page.tsx` in each application. Domain routes are file-system routes below `src/app`; nested `layout.tsx` files add dashboard/module layouts. `next.config.ts`, `tsconfig.json`, ESLint and PostCSS files configure each app. The root platform app's proxy redirects tenant-like localhost hostnames to port 3555. Tenant `src/proxy.ts` redirects bare localhost to the platform site and validates presence of a subdomain; these are routing conveniences, not API authorization.

## Tenant dashboard structure

`tenant_frontend/src/app/dashboard` contains route pages for academics/calendar, student admissions/parents/promotion, staff/instructors/leave/documents, HR recruitment/interviews, course content/homework, attendance, timetable, examinations/question bank, fees/payment gateways/follow-ups/collection, platform billing, transport, hostel, inventory/assets/purchases, library, payroll, health, expenses, announcements, notifications, audit logs, roles/institution settings, PTM, parent portal and system health. Dashboard UI is split under `src/components/dashboard/<domain>` with shared shell/sidebar, notification/profile controls and reusable table pieces. Public admission status, certificate/ID verification and PWA assets sit outside the dashboard route tree.

## State and data fetching

`src/providers/QueryProvider.tsx` provides TanStack Query. Domain hooks in `src/hooks/use*.ts` call the Axios client and define query/mutation behavior. Relevant global providers include `PermissionProvider`, `AcademicYearProvider` and query provider. `src/types/*.ts` contains domain DTOs. Shared utility modules cover API base URL, formatting, currency, CSV, avatar, breadcrumbs, payments and system health. The platform frontend also has a QueryProvider and payment hooks.

No Redux/Zustand state manager was identified in the top-level source inventory. Server data generally belongs in React Query; auth identity/permissions and academic year are exposed through providers/hooks. UI selection/filter state is local to pages/components. This split should be verified per feature before a global-state claim is made.

## API client and credentials

Both apps create Axios instances with `withCredentials: true` and use a 401 response interceptor. The interceptor serializes concurrent refresh attempts, posts to `/auth/refresh/`, retries the original request once, and rejects queued requests on refresh failure. Tenant app uses `tenant_frontend/src/lib/apiBase.ts`: production same-origin `/api`; local tenant host maps to `<school>.localhost:8000/api`; fallback is localhost API. Platform app reads `NEXT_PUBLIC_API_URL` and normalizes `/api` in `frontend/src/lib/axios.ts`.

Cookies carry JWTs; browser JavaScript does not read them because they are HttpOnly. `active_role` is stored in localStorage and sent/selected as UI context; backend authorization still checks role grants. Tenant Axios handles a 402 subscription-read-only response by showing a billing action. On refresh failure it clears active role and redirects to login for authenticated routes, while skipping public admission/career/pay/status paths. The platform app refreshes but does not contain the same navigation behavior.

## Forms and validation

`react-hook-form`, Zod and `@hookform/resolvers` are dependencies. Form implementations exist in route components and reusable dialogs/wizards. The tenant app uses stepwise admission/staff onboarding components. Validation exists both client-side and in Django serializers; server validation remains authoritative. Component-specific handling of loading, errors and toasts varies; there is no single app-wide error boundary contract established from the inventory.

## Access control and public flows

`PermissionProvider` consumes backend user/permission data, and sidebar/routes/components use permissions to decide visible actions. Dashboard layouts and route guards improve navigation behavior but do not secure records; backend DRF permissions and object queryset scoping are the security boundary. Public admissions, public careers, payment callbacks and verification pages intentionally operate without authenticated dashboard state. Tenant proxy host parsing is not a substitute for tenant middleware or host validation at Django/Nginx.

## Caching and risks

React Query caches server responses. Review query keys for tenant identity, role and academic year dimensions, mutation invalidation and cache clearing after logout or tenant switch. The same browser may access multiple tenant subdomains; an incorrect shared query key or persistent cache could display stale data, though separate host/app context reduces common collisions. The service worker `tenant_frontend/public/sw.js` and PWA manifest add an additional caching surface; verify that authenticated API responses are never cached by service-worker rules.

`NEXT_PUBLIC_*` variables are compiled into browser bundles and must contain public values only. Secret provider keys stay in backend environment. The `frontend` platform app's absence from root production Compose is an infrastructure mismatch, not a frontend code defect.

## Source map

Useful entry files: `frontend/src/app/layout.tsx`, `frontend/src/lib/axios.ts`, `frontend/src/providers/QueryProvider.tsx`; `tenant_frontend/src/app/layout.tsx`, `tenant_frontend/src/app/dashboard/layout.tsx`, `tenant_frontend/src/lib/axios.ts`, `tenant_frontend/src/lib/apiBase.ts`, `tenant_frontend/src/proxy.ts`, `tenant_frontend/src/providers/PermissionProvider.tsx`, `tenant_frontend/src/providers/AcademicYearProvider.tsx`, `tenant_frontend/src/hooks/`, `tenant_frontend/src/types/`, and `tenant_frontend/public/sw.js`.
