# Final Staging Accessibility QA & Verification Sign-Off

**Document Reference:** `docs/qa/final-staging-accessibility-signoff.md`  
**Application:** EduSekai / School Sansar ERP (`tenant_frontend`)  
**Standard Reference:** WCAG 2.1 Level AA and Applicable Level A Success Criteria (Targeted Remediation Scope)  
**Date:** November 16, 2026  
**Auditor:** Principal Accessibility Consultant & Senior WCAG 2.1 QA Documentation Reviewer  
**Current Verdict:** **VERIFIED WITH CONDITIONS**

---

## 1. Executive Summary

A targeted accessibility remediation has been implemented at the source level for `tenant_frontend`, encompassing opaque high-contrast focus indicator definitions, dashboard skip navigation targeting `#main-content`, public page document scroll restoration, and scoped `.dashboard-shell` scroll behavior.

Code-level integrity has been verified via:
- **Source-code inspection**: Completed across core UI primitives, layout files, and global stylesheets (`SOURCE VERIFIED`).
- **Static verification**: Strict TypeScript compilation passed with zero errors (`STATIC CHECK PASSED`).
- **Automated regression testing**: 231/231 automated tests passing (`AUTOMATED TESTS PASSED`).

**Critical Assessment Boundary:**  
Live browser testing has not yet been executed in Chrome or Edge against the staging environment. No staging URL or staging credentials were identified in the inspected repository. Consequently, all browser-dependent accessibility criteria—including rendered visual focus contrast, interactive skip navigation transfers, responsive reflow across viewports, 200%/400% browser zoom reflow, touch target dimensions, and modal focus traps—remain **BROWSER PENDING**. 

The current overall verdict is strictly **VERIFIED WITH CONDITIONS**.

---

## 2. Accessibility Assessment Scope and Limitations

### Explicit Scope Definition
This assessment focuses strictly on the specific accessibility remediation items implemented in EduSekai under the current modernization phase. It covers:
- Opaque, high-contrast focus indicators across interactive controls.
- Dashboard skip navigation targeting `#main-content`.
- Decoupling of global document scroll locking for public and authentication pages.
- Responsive reflow across desktop, tablet, and mobile viewports.
- Browser zoom reflow (200% and 400%).
- Keyboard navigation flow (`Tab`, `Shift + Tab`, `Enter`, `Space`).
- Dialog focus trapping and `Escape`-key dismissal behavior.

### WCAG Success Criteria Specifically Addressed
The remediation scope specifically targets the following selected WCAG 2.1 Level A and Level AA success criteria:
- **WCAG 2.1 SC 1.4.11 — Non-text Contrast (Level AA)**: Focus indicator boundary and offset contrast against adjacent backgrounds.
- **WCAG 2.1 SC 2.4.1 — Bypass Blocks (Level A)**: Skip link mechanism allowing direct bypass of repetitive chrome and navigation links to primary content.
- **WCAG 2.1 SC 1.4.10 — Reflow (Level AA)**: Multi-column content reflow to 320px CSS width without loss of information or dual-axis scrolling.
- **WCAG 2.1 SC 1.4.4 — Resize Text (Level AA)**: Text enlargement up to 200% without clipping or overlap.
- **WCAG 2.1 SC 2.1.1 — Keyboard (Level A)**: Full operation of interactive controls via standard keyboard interface.
- **WCAG 2.1 SC 2.1.2 — No Keyboard Trap (Level A)**: Ensuring keyboard focus is never locked within a component or modal dialog.

### Conformance Limitations & Non-Certification Notice
- **Not a Complete WCAG Audit**: This report is **not** a comprehensive or exhaustive WCAG 2.1 Level AA conformance audit. It evaluates only the targeted remediation items listed above.
- **Non-Exhaustive Scope**: Other WCAG success criteria (including but not limited to SC 1.1.1 Non-text Content, SC 1.2 Time-based Media, SC 1.3 Adaptable semantics, SC 1.4.3 Text Contrast, SC 2.2 Enough Time, SC 2.4 Navigable, SC 3.1 Readable, SC 3.2 Predictable, SC 3.3 Input Assistance, and SC 4.1 Robust) were not systematically audited across all 150+ routes and are outside the boundary of this remediation verification.
- **Source vs Runtime Distinction**: Several targeted criteria have currently been verified **only through source-code inspection and automated test suites**. Live browser verification in real user agents remains pending.
- **No Conformance Warranty**: Passing the selected checks in this report does **not** establish that every applicable WCAG success criterion has been satisfied or that the application has achieved overall WCAG 2.1 Level AA conformance.

---

## 3. Deployment & Staging Environment Analysis

Repository documentation (`DEPLOYMENT_ARCHITECTURE.md`, `deploy/README.md`, `backend/config/settings.py`, and `tenant_frontend/.env.local`) was audited to establish deployment topology:

| Environment Factor | Documented State in Repository | QA Assessment & Boundary |
| :--- | :--- | :--- |
| **Production Architecture** | Fully documented Docker Compose stack with Nginx, Gunicorn/Django API, Next.js 16 frontend container, Celery worker/beat, Redis, and PostgreSQL 15 volume for `schoolsansar.com`. | Confirms production design only. Production architecture cannot be assumed to represent staging. |
| **Staging Deployment Configuration** | **Not independently established in version control.** No staging Docker Compose file, staging subdomains, or staging environment variables exist in the codebase. | Staging deployment configuration must be confirmed by the infrastructure team. |
| **Database Isolation** | Production uses a dedicated volume `schoolsansar_db`. Django settings enforce `--confirm-database` flags for migrations. | **Staging database isolation is required but not yet verified.** Production isolation does not prove staging database isolation. |
| **Staging URL** | **Not identified in inspected files.** (Only production `schoolsansar.com` is referenced). | The staging URL cannot be guessed and must be explicitly provided. |
| **Staging Test Credentials & Tokens** | **Zero test credentials or tokens exist in repository.** | Non-production test credentials, tenant identifiers, and sample tokens must be provided prior to authenticated testing. |
| **Operational Safety Rules** | Strict prohibition on using production environments, submitting real payments, or altering live records. | Staging execution must operate in a non-destructive, isolated sandbox. |

---

## 4. Staging Test Plan (11 Target Routes)

The staging verification plan covers 11 application routes categorized by accessibility focus, authentication boundary, and data dependencies:

| # | Route | Category | Access / Data Requirements | Accessibility Scope & Planned Verification | Status |
|---|---|---|---|---|---|
| 1 | `/login` | Public Auth | Anonymous | Focus indicator rendering, error message contrast, vertical document scroll at 320px width & 400% zoom. | SOURCE VERIFIED / BROWSER PENDING |
| 2 | `/forgot-password` | Public Auth | Anonymous | Form input focus ring, submit button contrast, keyboard navigation flow. | SOURCE VERIFIED / BROWSER PENDING |
| 3 | `/reset-password` | Public Auth | Requires valid reset token (`?token=...`) | Token validation state, password input focus states, Enter-key form submission. | ACCESS PENDING / BROWSER PENDING |
| 4 | `/` | Public Landing | Anonymous | Primary landing page navigation focus, header action contrast, page scrolling. | SOURCE VERIFIED / BROWSER PENDING |
| 5 | `/verify/certificate/[id]` | Public Verification | Requires test certificate ID | Document verification card contrast, status badges, print layout reflow. | ACCESS PENDING / BROWSER PENDING |
| 6 | `/verify/id/[token]` | Public Verification | Requires test opaque ID card token | Verification card layout, avatar alternative text, modal contrast against canvas. | ACCESS PENDING / BROWSER PENDING |
| 7 | `/apply` | Public Admissions | Anonymous / Public | Multi-step form legends, select dropdowns, responsive keyboard navigation on mobile viewports. | SOURCE VERIFIED / BROWSER PENDING |
| 8 | `/pay/[token]` | Public Payments | Requires test fee invoice token | Fee summary contrast, payment method selector keyboard focus (Read-Only; no real transactions). | ACCESS PENDING / BROWSER PENDING |
| 9 | `/dashboard` | Protected Dashboard | Requires authenticated test session | **Skip navigation mechanism (`#main-content`)**, KPI metric card focus, sticky header focus occlusion check. | ACCESS PENDING / BROWSER PENDING |
| 10 | `/dashboard/students` | Protected Dashboard | Requires authenticated session (`view_student`) | Filter controls keyboard flow, desktop data grid vs mobile card display toggle, row action menus. | ACCESS PENDING / BROWSER PENDING |
| 11 | `/dashboard/fees/collect` | Protected Dashboard | Requires authenticated session (`collect_fee`) | Student selector dropdown, fee structure inputs, payment mode radios, action buttons. | ACCESS PENDING / BROWSER PENDING |

---

## 5. Methodologies & Criteria Boundaries

### A. Focus Indicator Contrast (WCAG 2.1 SC 1.4.11)
- **Nominal Mathematical Color Calculations**:
  - Light mode defined color: `#0369a1` (`sky-700`). Nominal mathematical contrast ratio against a pure `#ffffff` canvas is **5.93:1**.
  - Dark mode defined color: `#38bdf8` (`sky-400`). Nominal mathematical contrast ratio against a `#0f172a` (slate-900) canvas is **8.33:1**.
- **Qualification & Limitation of Color Calculations**:
  - These calculated contrast ratios apply **strictly and exclusively to the specified nominal color pairs**.
  - WCAG 2.1 SC 1.4.11 requires sufficient non-text contrast ($\ge 3:1$) against all relevant adjacent colors (both the interior component background and the exterior adjacent container/canvas).
  - A mathematical calculation against one assumed uniform background does **not** establish compliance across all components, varied surface colors, themes, gradients, modal overlays, active focus-visible rings, or dynamic component states (hover, active, disabled).
  - Actual rendered focus indicators must be inspected in a real browser (Chrome or Edge) using runtime color sampling to confirm that rendered contrast meets or exceeds 3:1 against actual adjacent pixels.
  - No claim of universal focus-indicator compliance is made.
  - Runtime focus indicator verification remains strictly **BROWSER PENDING**.
- **Planned Browser Verification — Not Yet Executed**:
  - Live inspection in Chrome and Edge using Tab / Shift + Tab navigation.
  - Verification that focus rings maintain an unclipped 2px boundary with visible 2px offset.
  - Verification across Buttons (Primary, Secondary, Destructive), Form Inputs, Select Dropdowns, Checkboxes, Radio Buttons, Switches, Sidebar Nav Links, and Dialog Action Controls.

### B. Skip Navigation (WCAG 2.1 SC 2.4.1)
- **Source Implementation**:
  - `<a href="#main-content" className="sr-only focus:not-sr-only ...">Skip to main content</a>` declared as the first focusable child in `tenant_frontend/src/app/dashboard/layout.tsx`.
  - Target container declared with matching ID: `<main id="main-content" tabIndex={-1} ...>`.
- **Planned Browser Verification — Not Yet Executed**:
  1. Load `/dashboard` in Chrome / Edge.
  2. Press `Tab` once from clean load $\rightarrow$ verify skip banner becomes visually visible at top-left.
  3. Press `Enter` $\rightarrow$ verify browser focus shifts directly to `<main id="main-content">`, skipping 18 header and navigation chrome controls.
  4. Press `Tab` again $\rightarrow$ verify focus resumes on the first interactive control within main content.
  5. Repeat verification on `/dashboard/students`.

### C. Responsive Behavior & Reflow (WCAG 2.1 SC 1.4.10)
- **Source Implementation**:
  - Desktop data table wrapped in `hidden md:block`.
  - Mobile card representation wrapped in `block md:hidden`.
- **Planned Browser Verification — Not Yet Executed**:
  The following 7 viewport widths are **planned test configurations, not completed tests**:
  - `320px × 568px` (iPhone SE minimum width / WCAG reflow baseline)
  - `375px × 667px` (iPhone 8 / SE2)
  - `390px × 844px` (iPhone 13 / 14)
  - `430px × 932px` (iPhone 14 Pro Max)
  - `768px × 1024px` (iPad portrait)
  - `1024px × 768px` (iPad landscape / Small laptop)
  - `1440px × 900px` (Desktop standard)
- **Touch Target Size & Usability Targets**:
  - A touch target dimension of $44 \times 44$ CSS pixels is utilized as a **recommended usability and design guideline** in this assessment.
  - It must **not** be represented as a mandatory WCAG 2.1 Level AA requirement. In WCAG 2.1, Target Size (SC 2.5.5) is a Level AAA success criterion, not Level AA. (Note: WCAG 2.2 introduced SC 2.5.8 Target Size (Minimum) at Level AA for $24 \times 24$ CSS pixels, but this evaluation is strictly scoped to WCAG 2.1 Level AA).
  - No claim is made that the application passes target-size requirements without actual runtime pixel measurements.
  - Responsive reflow, touch target sizing, and automatic switching between desktop tables and mobile cards cannot be claimed as passed until live browser execution evidence is recorded. All touch target size verification remains strictly **BROWSER PENDING**.

### D. Browser Zoom Reflow (WCAG 2.1 SC 1.4.10 / SC 1.4.4)
- **Source Implementation**:
  - Scoped scroll decoupling in `globals.css`: `html:has(.dashboard-shell), body:has(.dashboard-shell)` prevents global lock on public pages.
- **Planned Browser Verification — Not Yet Executed**:
  The following zoom levels are **planned test configurations, not completed tests**:
  - **200% Browser Zoom**: Content must reflow without loss of information or overlapping text.
  - **400% Browser Zoom** (at 1280px CSS width, equivalent to 320px viewport): Public pages (`/login`, `/forgot-password`, `/apply`) must reflow vertically with zero two-dimensional scrolling.
- Zoom reflow cannot be claimed as passed without actual browser zoom testing in Chrome or Edge.

### E. Keyboard Navigation & Modal Trapping (WCAG 2.1 SC 2.1.1 / SC 2.1.2)
- **Source Implementation**:
  - Radix UI primitives utilized for Dialog, DropdownMenu, and Select.
- **Qualification of UI Primitives & Keyboard Evidence**:
  - The use of accessible UI primitive libraries (e.g. Radix UI) does **not** automatically prove that every application interaction is keyboard accessible.
  - Actual runtime keyboard behavior depends fundamentally on developer implementation, custom wrapper configuration, surrounding parent/child DOM hierarchy, tab index assignments, and event propagation.
  - Keyboard accessibility cannot be generalized from individual isolated components to claim complete keyboard accessibility across all 150+ application pages.
  - Testing must specifically cover the designated interactive components and routes in the test plan.
  - Interactive keystrokes—including `Tab`, `Shift + Tab`, `Enter`, `Space`, and `Escape`—must be physically exercised in real user agents where applicable.
  - Critical modal behaviors—including initial focus entry, focus containment (trapping) within the dialog, backdrop dismissal, and clean focus restoration to the originating trigger element upon dismissal—must be verified in a live browser.
  - Keyboard navigation and modal focus trapping verification remains strictly **BROWSER PENDING**.
- **Planned Browser Verification — Not Yet Executed**:
  - Sequential `Tab` and `Shift + Tab` ordering throughout all interactive elements.
  - `Enter` and `Space` activation of custom buttons, switches, and checkboxes.
  - `Escape` key dismissal of open dialogs and sheets with focus restoration to trigger elements.
  - Verification that keyboard focus never becomes trapped in background containers while a modal is open.

---

## 6. Formal Verification Evidence Table

| Target Route | Verification Activity | Planned Environment | Expected Mechanism | Current Execution Evidence | Current Status |
|---|---|---|---|---|---|
| `/login` | Focus indicators & scroll | Chrome / Edge | Opaque 2px ring `#0369a1` on inputs; vertical scroll unblocked. | Source inspect passed; `accessibility-remediation.test.mjs` passed. Live browser test pending. | SOURCE VERIFIED / BROWSER PENDING |
| `/login` | 320px viewport & 400% zoom | Chrome / Edge | Form reflows vertically without horizontal scrollbar. | CSS `:has()` scope verified. Live zoom test pending. | SOURCE VERIFIED / BROWSER PENDING |
| `/forgot-password` | Focus & tab order | Chrome / Edge | Input & button focus visible; sequential tab navigation. | Source inspect passed. Live browser test pending. | SOURCE VERIFIED / BROWSER PENDING |
| `/reset-password` | Token-gated form focus | Chrome / Edge | Reset inputs render focus states cleanly. | Requires staging reset token. | ACCESS PENDING / BROWSER PENDING |
| `/` | Landing page navigation | Chrome / Edge | Header links and CTAs display visible focus ring. | Source inspect passed. Live browser test pending. | SOURCE VERIFIED / BROWSER PENDING |
| `/verify/certificate/[id]` | Certificate verification | Chrome / Edge | Badges show high contrast; document details readable. | Requires test certificate ID. | ACCESS PENDING / BROWSER PENDING |
| `/verify/id/[token]` | Student ID verification | Chrome / Edge | Opaque token verification view; accessible alt text. | Requires test opaque token. | ACCESS PENDING / BROWSER PENDING |
| `/apply` | Multi-step form reflow | Chrome / Edge | Long admission form scrolls naturally on 320px viewport. | Source inspect passed. Live browser test pending. | SOURCE VERIFIED / BROWSER PENDING |
| `/pay/[token]` | Invoice summary focus | Chrome / Edge | Payment selectors focusable (Read-Only; no real payments). | Requires test fee token. | ACCESS PENDING / BROWSER PENDING |
| `/dashboard` | Skip navigation | Chrome / Edge | Tab 1 reveals skip link; Enter moves focus to `#main-content`. | Source & unit tests pass. Live browser execution pending. | ACCESS PENDING / BROWSER PENDING |
| `/dashboard/students` | Table vs Mobile Card reflow | Chrome / Edge | Table at $\ge 768\text{px}$; Cards at $< 768\text{px}$; filter focus. | Source inspect passed. Live browser execution pending. | ACCESS PENDING / BROWSER PENDING |
| `/dashboard/fees/collect` | Fee form keyboard controls | Chrome / Edge | Inputs & radios show distinct focus rings with 2px offset. | Source inspect passed. Live browser execution pending. | ACCESS PENDING / BROWSER PENDING |

---

## 7. Defect Management & Current Findings

### Formal Defect Statement
**No defects were identified during the source-level inspection and automated checks performed. Live browser testing has not yet been completed, so this does not establish that the application has zero accessibility defects.**

Any accessibility defects identified during future live staging execution will be logged using the following schema:
- **Defect ID & Route**: Exact route URL and active viewport width.
- **Severity**: Critical (WCAG Level A blocker), Major (WCAG Level AA failure), Minor (Usability enhancement).
- **Reproduction**: Step-by-step keystrokes and browser setup.
- **Observed vs Expected**: Concrete runtime behavior vs WCAG success criteria.
- **Minimal Safe Fix**: Targeted component correction with regression risk analysis.

---

## 8. Remaining Blockers for Staging Verification

Execution of live browser testing is currently blocked by the following missing staging prerequisites:

1. **Staging Environment Base URL**: Must be confirmed (cannot be inferred from production `schoolsansar.com`).
2. **Staging Test Account**: Non-production credentials with administrative and staff privileges (`qa_admin` or equivalent).
3. **Staging Tenant Confirmation**: Dedicated non-production tenant schema.
4. **Non-Destructive Test Tokens**:
   - Sample test certificate ID for `/verify/certificate/[id]`
   - Sample test ID card opaque token for `/verify/id/[token]`
   - Sample fee invoice token for `/pay/[token]`
   - Sample password reset token for `/reset-password`

---

## 9. Final Closure Checklist

The following criteria must be fulfilled to transition from `VERIFIED WITH CONDITIONS` to `FULLY VERIFIED`:

- [ ] Staging URL confirmed.
- [ ] Non-production test account obtained.
- [ ] Staging tenant confirmed.
- [ ] Test certificate ID obtained.
- [ ] Test student ID token obtained.
- [ ] Test invoice token obtained.
- [ ] Focus indicators tested in Chrome/Edge.
- [ ] Skip navigation tested.
- [ ] All seven viewport widths tested.
- [ ] 200% and 400% zoom tested.
- [ ] Keyboard navigation tested.
- [ ] Dialog focus and Escape behavior tested.
- [ ] Screenshots or other evidence recorded.
- [ ] All discovered defects resolved and retested.

---

## 10. Final QA Verdict

### **VERIFIED WITH CONDITIONS**

**Scope Qualification:**  
*This verdict applies only to the targeted accessibility remediation scope documented in this report. It must not be interpreted as full WCAG 2.1 Level AA certification or comprehensive accessibility conformance.*

**Audit Determination Summary:**
- **Source-Level Remediation**: **REPORTED COMPLETE**. Code inspections verify implementation of opaque 2px focus indicators, skip navigation link targeting `#main-content`, and scoped scroll lock decoupling.
- **Static Analysis & Type Checking**: **STATIC CHECK PASSED** (`tsc --noEmit` exit code 0).
- **Automated Regression Suite**: **AUTOMATED TESTS PASSED** (231/231 automated tests passing).
- **Staging Browser Verification**: **BROWSER PENDING**. Live execution across Chrome/Edge, responsive viewports, 200%/400% zoom, touch target dimensions, and keyboard trapping remains outstanding.
- **Required Action for Full Sign-Off**: Genuine manual or automated verification in the live staging environment once staging access parameters are provided.
