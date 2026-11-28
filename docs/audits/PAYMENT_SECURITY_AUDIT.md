# Payment and Financial Security Audit — Progress Record

**State: in progress.** Platform signup and selected tenant fee/payment settlement paths plus eSewa/Razorpay adapter verification code have been inspected. Full fee endpoint/model/test coverage, provider lifecycle edge cases and refund operations remain outstanding.

**Progress checkpoint (2026-11-14):** No new payment implementation paths were reviewed in the current continuation. The application inventory is 26/33 touched and 11/33 complete; `fees`, `payments` and `billing` remain partial. Effective route denominator across tenant and public URLConfs is 1,709 documented path/method pairs (753 path patterns); source-reviewed numerator is 344 (20.13%), and financial route review remains a subset. See `API_IMPLEMENTATION_INVENTORY.md` and `EFFECTIVE_API_ROUTE_INVENTORY.md`. No test, database, or provider operation was run.

## Signup eSewa path reviewed

- `payments.views.InitPaymentView`: requires nonempty secret and valid configured amount; rejects unsafe test provider config in production; validates registration before storing; persists signed amount and unique transaction UUID.
- `payments.utils.decode_and_verify_signup_callback`: size-bounded decoder imported from `fees.gateways`; requires provider identity/amount/status fields in signed field names; HMAC compare uses constant-time comparison. Caller also validates transaction UUID, product code, decimal amount and `COMPLETE`.
- `payments.services.record_confirmed_payment`: `select_for_update()` around state transition; paid status is monotonic; late payment is honored if signup password retained; subdomain reservation conflict becomes attention-needed.
- `_claim_for_provisioning()` is conditional UPDATE, preventing two concurrent provisioning claims.
- Provisioning is retryable and stores organization link as soon as schema exists; password is cleared after success. Reconciliation batches and time-budgets provider lookups.
- Provider helper inspection confirms bounded decoding, required signed identity fields, constant-time HMAC verification and eSewa status response matching for transaction UUID/product/amount (`fees/gateways.py:199-282,351-488`). Razorpay callback verification checks signature then fetches payment from provider and validates order/payment identity, captured status, currency and exact amount (`fees/razorpay.py:124-190`). This is source review, not a provider integration test.

## Tenant fee payment paths inspected partially

- `RecordPaymentView`/`record_payment` require `collect_payments`; allocation sum, positive amount, fee ownership, status and outstanding balance are checked under `transaction.atomic()` and stable `select_for_update()` locks (`fees/views.py:262-295`, `fees/services.py:392-476`).
- `ReversePaymentView`/`reverse_payment` require `collect_payments`; original row lock and `OneToOneField(reverses)` constrain duplicate reversals. Online-origin payment is not locally reversed because that would not refund the gateway charge (`fees/views.py:297-314`, `fees/services.py:480-530`).
- Online initiation authorizes staff, self or linked parent at the view layer, ignores client-supplied return/failure URLs, verifies positive amount/allocation ownership/balances, then creates provider order (`fees/views.py:558-630`, `fees/services.py:532-690`). Important race: initiation validates outstanding amounts before settlement but does not reserve or lock fee balances; two concurrent orders can each be created for the same outstanding amount. Settlement locks and rechecks balances, so it avoids double allocation, but a second already-captured provider payment may require manual reconciliation. This is a potential reliability/financial-operations risk, not a confirmed double-credit defect.
- Browser callback and webhook settlement require signed callback or server-to-server provider status evidence, recheck provider/order/amount, lock order and fee rows, and settle once. Conflicts and late captures route to `reconciliation_required` (`fees/services.py:693-930`, `fees/gateway_views.py:161-201`).
- Public pay links are signed bearer tokens capped at 14 days; the unauthenticated detail response includes student name and fee names/balances, and POST can initiate payment (`fees/paylinks.py`, `fees/paylink_views.py:21-95`). A leaked URL enables this limited disclosure and payment initiation until expiry; link logging, revocation and issuance channels need review.
- Student fee, payment-history and receipt endpoints enforce self/parent relationship or staff permission through helper checks (`fees/views.py:141-179,316-361`, `fees/services.py:65-164`). These are selected paths, not a complete endpoint audit.
- Potential race FIN-001: `record_payment()` row-locks StudentFee records, but `update_student_fee()` and `cancel_student_fee()` check allocation existence and save without locking/atomicity (`fees/services.py:321-389` vs `:392-476`). Concurrent fee edit/cancel can race a payment. No race test was run.

## Platform Razorpay path reviewed

- Signup confirmation validates checkout signature, finds payment by stored gateway order ID, then queries Razorpay server-side and requires matching payment ID/order ID, captured status, INR and exact amount.
- Subscription webhook HMAC validates raw body, max body size, JSON object. `subscription.charged` requires captured payment, INR and stored mandate amount, then makes paid invoice; invoice payment ID is unique.
- Pay-now confirm is tenant-scoped by subscription and stored order ID, checks signature and performs server-side payment lookup before marking invoice paid.
- Receipt/refund semantics for school fees are not yet reviewed; the signup payment itself has no refund path in the inspected files.

## Open payment questions (not yet findings)

1. Concurrent pay-now/subscription renewal requests and invoices need full source/race review.
2. Are invalid/void/failed invoice states barred from `mark_invoice_paid` at every caller?
3. Does provider callback replay after provisioning have only idempotent responses and no duplicate subscription/invoice?
4. Full fee gateway configuration, receipt delivery and refund operations remain to inspect.
5. Inspect all fee models/serializers/endpoints and all security/payment test assertions; no tests were run.

No payment finding is assigned to these open questions until code and tests are inspected.

## Continued audit checkpoint

No new payment-source evidence changed the classification of FIN-001 in this continuation: the fee edit/cancel versus payment allocation race remains a potential Medium financial-consistency defect based on mismatched locking paths, not a runtime-reproduced race. The payment provider lifecycle, all fee serializers/endpoints, refunds and concurrency tests remain incomplete. No tests or database operations were performed.
