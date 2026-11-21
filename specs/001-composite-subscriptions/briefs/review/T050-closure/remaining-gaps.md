# Finite T050 corrective list after complete scoped audit

**T050_REMAINING.** GAP-01 is accepted in T050kt commit `a1cd80b924fd9e558b217e7734ff5002ae9f985f`. The entire remaining scoped reconciliation finds **14 additional requirement-backed groups / 34 named source boundaries**, GAP-02–GAP-15. Analysis continued through all remaining review rows. These are audit findings only; no additional tests/references/mutations/production changes were written.

T050 requires explicit composite refusal or appropriate dispatch before every required independent caller’s own effects. T052 explicitly names admin supply/approval/deletion; T053 names customer MiniApp purchase/invoice/retrieval and relevant unsupported continuations. FR081/application fixed-inventory rules prohibit accidental legacy supply/grant/deletion. Each group below identifies the missing observation and smallest separate corrective scope. Preserve valid legacy and unrelated-composite controls. Original36 and earlier accepted evidence stay accepted within their finite bounds; they are not reopened by these omissions.

## GAP-02

**Requirement:** T052 supply routes; FR081/FR005/NG01.

**Missing independent caller observations:**

- [api_edit_reseller](/home/nojan/projects/shopvpn-develop/Shopvpn/admin_panel/server.py:4154): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: profile/status when submitted → supply model → selected positive product credit/log → panel setting when submitted → admin audit. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** GAP01 is the delta POST; this PATCH independently normalizes single/list selections and writes supply model/credit/log/audit.

**Smallest separate corrective scope:** one positive fixed-supply PATCH family,including single/list selector and exact retained legacy inventory; no generic profile/tier/destructive matrix.

## GAP-03

**Requirement:** T052 supply/grant; FR081/NG01.

**Missing independent caller observations:**

- [api_make_user_reseller](/home/nojan/projects/shopvpn-develop/Shopvpn/admin_panel/server.py:4723): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: authenticated validated tier/body → actual _provision_reseller_tier(is_change=False) call; no separate prior grant. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [_provision_reseller_tier](/home/nojan/projects/shopvpn-develop/Shopvpn/admin_panel/server.py:4587): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: initial selected fixed-supply request creation → audit → status/FSM/notification or actual no-bot grant; destructive is_change=True excluded. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** Initial fixed-supply creation is a grant path; is_change/tier-replacement wipe stays T192 and cannot waive initial supply.

**Smallest separate corrective scope:** one initial make-reseller fixed-supply family with actual wrapper/helper observations; exclude change-tier wipe/T192.

## GAP-04

**Requirement:** T052 supply approval; FR081/NG01.

**Missing independent caller observations:**

- [api_quote_reseller_request](/home/nojan/projects/shopvpn-develop/Shopvpn/admin_panel/server.py:4339): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: quote/status persistence → attributed admin audit → actionable customer payment notification. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** T050ej/ek tests lower SQL approval, not this route quote/status/audit/payment publication.

**Smallest separate corrective scope:** one actual signed supply-request quote family; preserve nonfixed legacy requests.

## GAP-05

**Requirement:** T052 supply approval/fulfillment; FR081/NG01.

**Missing independent caller observations:**

- [api_approve_reseller_request_payment](/home/nojan/projects/shopvpn-develop/Shopvpn/admin_panel/server.py:4387): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: own payment approval claim → audit → dedicated-bot FSM/notify or no-bot finalizer. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [_finalize_no_bot_reseller_request_web](/home/nojan/projects/shopvpn-develop/Shopvpn/admin_panel/server.py:4423): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: reseller settings/registration → selected fixed product credit/log → request completion → notifications. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** Lower SQL and generic reseller payment helpers do not invoke this HTTP approval or stored no-bot grant.

**Smallest separate corrective scope:** one HTTP approval family plus a bounded independent no-bot fulfillment observation family if needed for review size; do not retest generic lower SQL helper.

## GAP-06

**Requirement:** T052 legacy supply approval; FR081/NG01.

**Missing independent caller observations:**

- [cb_resreq_approve](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:5822): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: claim_reseller_request → actionable panel-pick prompt. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [cb_resreq_panel](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:5845): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: resreq_request_id/panel FSM data → waiting_price state → price prompt. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [process_resreq_price](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:5863): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: persist resreq_price → fixed-tier payment-method FSM/menu; commission/discount branches are not invented fixed selectors. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [cb_resreq_payment_methods](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:5959): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: toggle persisted method selection or confirm quotation/status/audit → state clear → actionable payment notification. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** Existing request creation/payment-choice tests do not execute these admin review and quote continuations before their own state/publication effects.

**Smallest separate corrective scope:** one bounded Telegram fixed-supply review/quotation workflow; list each independent callback/continuation assertion; no arbitrary commission/discount tier Cartesian cases.

## GAP-07

**Requirement:** T052 legacy supply approval/fulfillment; FR081/NG01.

**Missing independent caller observations:**

- [cb_resreq_payok](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:6125): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: payment approval claim → audit → dedicated FSM/notification or no-bot finalizer. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [_finalize_no_bot_reseller_request](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:6208): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: registration/settings → selected fixed product credit/log → request completion → messages. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** Shared SQL approval does not protect this Telegram claim/audit/state write or separate no-bot grant.

**Smallest separate corrective scope:** one Telegram payment-approval family and,if review size requires,one no-bot continuation family; lower SQL ej/ek is reusable but insufficient for these callers.

## GAP-08

**Requirement:** T053 fixed supply continuations; T052 grant; FR081/NG01.

**Missing independent caller observations:**

- [reseller_request_continue](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5264): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: waiting_bot_token FSM data/state → token prompt. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [reseller_request_bot_token](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5276): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: remote bot identity read → stored bot token/request data → owner-confirmation FSM/prompt. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [reseller_request_owner_id](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5306): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: stored owner id → requester FSM/confirmation or external-owner notification. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [reseller_request_owner_id_confirmed](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5567): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: requester state.clear → dedicated fixed-supply finalizer. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [reseller_request_owner_confirm_external](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5580): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: edit external confirmation markup → dedicated fixed-supply finalizer. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [reseller_request_owner_reject_external](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5601): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: request owner reset → requester FSM → notification. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [_finalize_dedicated_bot_reseller](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5380): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: provisioning claim → registration/files/settings → selected fixed product credit → request completion/notification; T192 preexisting-file protection separate. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** Original15/16 cover supply/payment/receipt, not stored post-approval token/owner setup and terminal fixed grant. Generic owner retry prompt has no selected-record effect and is not another gap.

**Smallest separate corrective scope:** two bounded units: persisted token/owner preparation; self/external decision and dedicated grant continuation. Each listed independent caller needs an observation. No ownership redesign,real bot,or protected-file recovery campaign.

## GAP-09

**Requirement:** T053 unsupported supply; FR005/NG01.

**Missing independent caller observations:**

- [reseller_request_pay](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5007): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: callback answer → actual selected request payment-menu publication. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [_send_reseller_payment_menu](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:4625): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: effective methods/tier reads → selected request actionable payment-method menu. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** Original16 invokes choose_payment/phone/receipt, not this earlier actionable payment-menu entry.

**Smallest separate corrective scope:** one actual pay-entry/menu family; accepted choose_payment starts later and is retained.

## GAP-10

**Requirement:** T053 unsupported fixed-supply request; FR081/NG01.

**Missing independent caller observations:**

- [reseller_request_cancel](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_user.py:5109): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: owned selected request status=cancelled → edited message/answer. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [cb_resreq_reject](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:6026): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: reject request FSM data → waiting_reject_reason state → reason prompt. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [cb_resreq_payreject](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:6080): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: payment-reject FSM data → waiting_reject_reason state → reason prompt. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [process_resreq_reject_reason](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:6094): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: state.clear → actual reject/status → audit → admin/customer messages/menu. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [cb_resreq_admin_cancel](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:6352): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: request cancellation → affected requester FSM clear → audit → notification. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [api_reject_reseller_request](/home/nojan/projects/shopvpn-develop/Shopvpn/admin_panel/server.py:4779): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: reject/status persistence → admin audit → notify_user. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [api_cancel_reseller_request](/home/nojan/projects/shopvpn-develop/Shopvpn/admin_panel/server.py:4799): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: admin cancellation → affected main-bot FSM clear → audit → notify_user. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** The selected fixed-supply request must not enter the legacy unsupported request lifecycle before caller-local status/FSM/audit/notification effects. This adds no refund/compensation or generic management contract.

**Smallest separate corrective scope:** one selected fixed-supply cancellation observation; preserve ordinary volume/commission legacy cancellation,not new financial compensation; one bounded Telegram fixed-request termination family with separate initial/reason/cancel caller observations; no generic admin lifecycle redesign; one HTTP fixed-request reject/cancel family; not a broad admin UI matrix.

## GAP-11

**Requirement:** T053 customer purchase/retrieval; FR005/NG01.

**Missing independent caller observations:**

- [api_catalog](/home/nojan/projects/shopvpn-develop/Shopvpn/miniapp/server.py:1118): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: selected active product legacy stock count → successful product/pricing/stock payload. Preserve exact permitted legacy/unrelated-composite state and attribution.
- [api_tier_quote](/home/nojan/projects/shopvpn-develop/Shopvpn/miniapp/server.py:1690): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: selected product legacy tier quantity/pricing calculation → quote response. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** T050h POST checkout/invoice ENDPOINTS excludes both GETs. Customer purchase/retrieval is explicitly T053, distinct from broader owner-web management.

**Smallest separate corrective scope:** one coherent customer catalog/quote family with both actual GET caller observations; h reference/tests cover POST checkout/invoices only.

## GAP-12

**Requirement:** T053 retrieval; FR005/NG01 fixed inventory.

**Missing independent caller observations:**

- [api_reseller_overview](/home/nojan/projects/shopvpn-develop/Shopvpn/miniapp/server.py:470): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: tenant-owner selected fixed inventory rows → product_id/name/qty export. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** T050i named customer service/invoice routes omit this tenant-owner selected fixed-inventory export. Generic api_me counts/wallet select no individual inventory entitlement.

**Smallest separate corrective scope:** one authenticated fixed-inventory retrieval family; preserve generic account/topup/nonfixed dashboard semantics.

## GAP-13

**Requirement:** T050 legacy deletion isolation; FR081/NG07 unsupported customer MiniApp.

**Missing independent caller observations:**

- [api_delete_order_config](/home/nojan/projects/shopvpn-develop/Shopvpn/miniapp/server.py:565): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: owned bank-config delete_owned_config → associated-order hiding. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** T050j tests CUSTOM mutation URLs; this customer bank DELETE directly calls delete_owned_config/order hiding. FR081 legacy deletion plus inherited MiniApp customer mutation boundary apply. Telegram/owner-web bank tests are different callers; no broad admin expansion.

**Smallest separate corrective scope:** one customer bank DELETE family; custom MiniApp mutations and Telegram/admin-bank deletion are different callers; no broad admin-management expansion.

## GAP-14

**Requirement:** T052 legacy approval/fulfillment; FR081.

**Missing independent caller observations:**

- [cb_check_noapay_invoice](/home/nojan/projects/shopvpn-develop/Shopvpn/handlers_admin.py:2563): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: remote try_verify_and_finalize/status/claim → paid-order branch finalizer/messages. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** T050aw tests USER Noapay; bn–bu test ADMIN Aban/BluPal. Noapay helper/webhook acceptance cannot observe this admin callback before remote verify/status/claim.

**Smallest separate corrective scope:** one actual authorized Noapay admin-check family with reused downstream legacy evidence. USER Noapay,Aban/BluPal admin and webhook/helper tests are not this callback.

## GAP-15

**Requirement:** T053 invoice side-effect boundary and T052 direct fulfillment dependency; FR081.

**Missing independent caller observations:**

- [api_nowpayments_ipn](/home/nojan/projects/shopvpn-develop/Shopvpn/miniapp/server.py:2611): With valid unrelated preconditions and the selected fixed/composite record, explicit composite refusal/dispatch must precede: selected nowpayments invoice merge_extra_invoice_meta(payment_id,payment_status); later _remote_state consumes stored payment_id. Preserve exact permitted legacy/unrelated-composite state and attribution.

**Why accepted/later evidence does not close it:** IPN merges payment_id/payment_status on a selected invoice; subsequent _remote_state reads that persisted payment_id. Accepted create/check/process/Stars adapters are different callers. Protocol signature/classification characterization cannot protect this upstream metadata write.

**Smallest separate corrective scope:** one actual signed IPN invoice-metadata family,including incompatible selected order/product and exact legacy/unrelated topup controls; no wire/protocol or provider redesign.

## Retained bounds

Preserve approved ordinary composite manual payments/full renewal, unrelated topups, invite-only rewards/relationships and nonfixed/freeform reseller requests. Generic account/support/payment-method information remains allowed. Broader owner-web read/control and administrative MiniApp management remain explicit later dispositions. T192 infrastructure/retained-evidence destruction, T211–T214 positive owned checkout/payment-attempt receipt workflows and live/G-P/release gates remain separate. No atomicity, recovery, compensation, concurrency or authority closure is claimed. T014/T016 races remain diagnosed, unfixed and unwaived.

No additional correction is authorized by this record. T050–T053 remain unchecked.
