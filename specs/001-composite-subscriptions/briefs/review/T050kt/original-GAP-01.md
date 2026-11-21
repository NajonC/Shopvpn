# GAP-01 — independent admin fixed-product inventory supply caller

Verdict: **T050_REMAINING / GAP_FOUND**. Requirement-backed missing caller evidence; not a new implementation defect being charged to T050. Production safeguards remain assigned to T052. No correction work launched.

## Contract and actual source

- tasks.md:290 T050 requires tests for **every legacy path listed in T051–T053**, with explicit composite refusal before effects and preserved legacy behavior.
- tasks.md:441–445 T052 explicitly includes `admin_panel/server.py`'s **delete and supply routes**, with composite rows routed/refused and no legacy claims/provisioning/rewards.
- spec.md:330 FR-081: “Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic.”
- spec.md:216 FR-005 and :375 NG-01 exclude composite reseller/supply/fixed inventory while preserving legacy surfaces.
- contracts/application.md:25 explicitly lists reseller supply and **fixed inventory** among the entry points that must explicitly reject composite requests before side effects.

Actual independent caller: `admin_panel/server.py:4210 api_adjust_reseller_product_inventory`, registered once at :4209 as `POST /api/resellers/{tg_id}/products/{product_id}/inventory`. Its body selects a product and, after active-reseller and active/auto-product admission, calls `db.adjust_reseller_product_credit(tg_id, product_id, body.delta, admin_id=admin['id'], reason=body.reason)` and then `db.log_admin_action(...)` with action `reseller_product_inventory`. It has its own admission and direct effects; no covered selector, fulfillment caller or `_build_reseller_self_config` executes on this path.

For an otherwise valid selected active auto-provision product carrying projected `service_kind='composite'`, and a valid active reseller/admin with a positive nonzero integer delta, the route has no discriminator branch before the credit call. `database.py:7456 adjust_reseller_product_credit` performs INSERT/UPDATE of `reseller_product_credit`, then INSERT of `reseller_credit_log`, in its own connection context; the route's admin audit follows that call. No provider provisioning or remote fault is needed to reach these local grant effects. This is fixed-product supply credit, not unrelated wallet topup or free-form GB credit.

## Missing observation / why accepted evidence does not substitute

Repository-wide searches of tests and accepted source artifacts for `api_adjust_reseller_product_inventory`, `adjust_reseller_product_credit`, the route's inventory path and `reseller_product_inventory` found no execution test of this endpoint or composite admission assertion at this caller. The only related inventory tests exercise reseller product-inventory **reads/selection**; the credit-grant calls in fixtures seed other tested callers.

- Original #13/#14, T050jv/jw, invoke `reseller_panel_open`, `cb_reseller_fixed_product`, random/manual fulfillment; they test selection, consume/provision/mirror/record/compensation. They never invoke this independent admin supply adjustment.
- T050e covers reseller provisioning helper admission, not this caller before a grant.
- T050g covers reseller self-config web routes via `_build_reseller_self_config`; it consumes credit after remote provision and has distinct route/auth/result semantics. It does not call the admin inventory adjustment endpoint.
- Original #15/#16 cover supply-request FSM/payment/receipt; their request writes, invoices and notifications are not a direct admin credit grant.
- Original #34's word “inventory” names `api_delete_config`, deleting unused bank configurations at `/api/configs/...`; it is a separate namespace, route and effect.
- Accepted direct reseller settlement/finalization callers and lower SQL/provisioning/compensation controls cannot establish admission at this route. The discovered route bypasses them.

There is no accepted reference invocation or relevant missing/late/over-strict mutant observation for **this caller**. Artifact identity, the original36's accepted status and the final suite's exact baseline match do not supply the missing assertion.

## Scope reconciliation

This finding is inside T052's expressly named **supply routes**, reinforced by FR-081's supply/grant prohibition and the application contract's fixed-inventory language. It does not expand T050 to every web service read/control route. The Astra disposition for broader web toggle/rename/auto-renew/cut/read/history does not name or justify postponing this direct supply/grant route. Its original36 were a baseline, not proof that no other required caller exists.

T192 concerns destructive loss of protected evidence/work/history/cleanup responsibility (factory reset, removals, tier/ownership changes, purge). A standalone positive fixed-product inventory grant through this endpoint is not such a destructive infrastructure or tier-change operation. T211–T214 concern owned checkout/payment-attempt receipt association, which this route does not use. Neither is a justified later-task disposition for this missing supply admission test.

No blanket ordinary composite payment/full-renewal refusal, unrelated topup restriction, invite-only reward restriction or free-form reseller GB-credit prohibition follows from this finding. Negative composite adjustments/remediation semantics, arbitrary deltas/faults, other admin routes, concurrency/durability/authority redesign and production implementation are **not** charged by GAP-01.

## Smallest corrective scope — recommendation only, not authorization

One bounded **test-only** caller family for this actual signed admin POST route, with a valid reseller, valid admin permissions, active auto-provision selected product and positive integer supply delta:

1. Selected composite product metadata (dict/sqlite projection consistent with installed guard fixtures): explicit refusal/dispatch before any `adjust_reseller_product_credit` invocation, quantity change, credit-log row or admin-audit row.
2. Missing/legacy discriminator and an unrelated composite-product control: preserve exact selected reseller/product quantity, credit-log attribution/reason and admin-audit behavior. Do not ban all supply because an unrelated composite product exists.
3. Required source-only passing minimal reference plus independent missing-guard, late-credit/log/audit and over-strict variants, judged by intended caller/assertions, then applicable offline acceptance.

Do not add a generic SQL-helper campaign or new production safeguard as part of the correction. Production guard implementation remains T052. No tests, references or mutations for this family were added/executed in this closure audit; owner authorization is required before further corrective work. This is the smallest **known** gap, not a guarantee that a subsequent full closure reconciliation finds no others.
