# T050 Post-Batch99 Combined-Gap Closure Inventory

- **Created**: Batch 100 (`2026-12-05`) on branch `001-composite-subscriptions-impl`
- **Entry baseline**: Batch 99 settlement `c592e6466044f49aa5b875d3c8ae1ff676670ff5` + skill-only commits `60c33d42..e90fbd50` (`21,722` unique tests, `16,609` pass + `5,113` declared missing-T051–T053 failures, runner `d10259a04ebb42b8b10eec97b8e7e2eb`)
- **Authoritative audit sources combined**:
  1. Astra 6.2 independent coverage audit register: `/home/nojan/.local/state/shopvpn-T050-audit-c592e646-6aXohUcE/findings.tsv` (236 rows across T051–T053 callers/selectors).
  2. Neon independent source-to-test audit (thread `6e3c1c73-0992-4d28-b0d1-b3c41fa2fde1`), adding 3 real gaps (+ 1 optional setting hook) absent from Astra's register (`reseller_auto_provision.py` `main_db` `fixed_product`, polymorphic `source='test'` `custom_configs.product_id -> test_config_plans` + inactive test plan in `api_test_config_status`, `config_delivery.py` typed order associations, and optional referral free-config reward config hooks).
- **Current status after Batch 106**: **14 of 14 packets CLOSED (P1–P14); 0 packets REMAINING**. All 236 rows of Astra `findings.tsv` (`L2..L237`) and all Neon independent audit items (including the referral free-config reward hooks) are closed. `T050` is marked `[X]` in `specs/001-composite-subscriptions/tasks.md`; `T051`, `T052`, `T053` remain unchecked `[ ]`.

---

## Summary Table (Batches 100–106)

| Batch | Packet | Status | Scope Summary | Audit Provenance |
| --- | --- | --- | --- | --- |
| **Batch 100** | **P1** (`T050-CG-P01`) | **CLOSED** | T051 native SQL selectors (`database.py:6147,6170,6214,6236,6314,6330,7204`) + all 4 T051 workers (`renewal_reminders.py:32,106,132,189,215`, `connect_alerts.py:47,115`) on real migrated/optional/pre-migration schemas with parent-only markers | Shared (Astra `findings.tsv:2-8` + Neon Gap 1) |
| **Batch 100** | **P2** (`T050-CG-P02`) | **CLOSED** | Global `database.py:6055` `expire_stale_card_to_card_invoices` directly + permitted legacy calls to `handlers_user.py:334` `cb_check_card_auto`, `miniapp/server.py:3340` `api_card_auto_invoice_status`, `card_to_card_payment.py:119` `match_and_complete`, `miniapp/server.py:3351` `api_sms_forwarder_webhook` (matched & unmatched SMS) | Shared (Astra `findings.tsv:140-144` + Neon Gap 3) |
| **Batch 101** | **P3** (`T050-CG-P03`) | **CLOSED** | Reseller supply (`reseller_auto_provision.py:36,226` `fixed_product` via `main_db.get_product`), native `database.py:2882` `get_reseller_product_inventory` (`handlers_user.py:2302,2326`), `miniapp/server.py:470` `api_reseller_overview` (retained positive fixed inventory after switch to `volume_credit`), and `handlers_user.py:4732,4814,4972` all-composite fixed-tier/model FSM | Neon Gap 2 + Astra `findings.tsv:16-18,180-182` |
| **Batch 101** | **P4** (`T050-CG-P04`) | **CLOSED** | Mini App selected GETs (`miniapp/server.py:2959` `api_list_public_gateways` with explicit `product_id`, `miniapp/server.py:506` `api_orders` pending `custom_product_id` & non-blocking omitted `is_renewal`, `miniapp/server.py:1356` `api_expiring` bank row) and legacy reverse `orders.config_id` + bank product in `miniapp/server.py:565` `api_delete_order_config` & `admin_panel/server.py:2632` `api_user_config_delete` | Astra `findings.tsv:19-22,179` |
| **Batch 102** | **P5** (`T050-CG-P05`) | **CLOSED** | Typed order associations at receipt & delivery callers: `miniapp/server.py:3779` `api_order_receipt` (`custom_product_id`, renewal target/product), `handlers_user.py:1560` `receive_receipt` & `L5127` `reseller_request_receipt_catch` (`products.service_kind`, `custom_product_id`, renewal target/product), and `config_delivery.py:133` `deliver_config_to_user` (native `products.service_kind`, `custom_product_id`, renewal target/product when `product_id == 0`) | Shared (Astra `findings.tsv:23,82-83` + Neon Gap 5) |
| **Batch 102** | **P6** (`T050-CG-P06`) | **CLOSED** | Polymorphic `source='test'` `custom_configs.product_id -> test_config_plans` (refusal/exclusion + bidirectional non-false-positive on numeric ID collision with `custom_config_products`) across all 5 `source='test'`-permitting/handling Mini App routes (`api_custom_configs`, `api_delete_custom_config`, `api_custom_config_history`, `api_sub_info`, `api_expiring`), owner web (`api_admin_custom_config_delete`/`transfer`), and `miniapp/server.py:1151` `api_test_config_status` (inactive composite test plan) | Neon Gap 6 |
| **Batch 103** | **P7** (`T050-CG-P07`) | **CLOSED** | `ai_support.py` parent-record resolution: `_tool_check_account_status` (`L575`), `_resolve_service_target` (`L874`), `_prepare_renewal` (`L925`), and all custom/stock/renewal AI tools (`L982-1178`) when only parent `products`/`orders`/`custom_config_products`/`test_config_plans` is composite (real migrated schema) | Shared (Astra `findings.tsv:58-71` + Neon Gap 4a) |
| **Batch 103** | **P8** (`T050-CG-P08`) | **CLOSED** | `handlers_user.py` service & AI-dispatch parent-record resolution: `_my_orders_items` (`L2671`), service read/mutation handlers (`T050w`–`T050ab`, `T050jz`–`T050ke`), and AI-dispatch handlers (`T050kl`–`T050kq`, `L5744-6204`) with parent-only markers | Shared (Astra `findings.tsv:24-44,72-81` + Neon Gap 4b) |
| **Batch 104** | **P9** (`T050-CG-P09`) | **CLOSED** | `handlers_user.py` Telegram renewal flow parent-record resolution: `cb_service_renew_start` (`L3545`), `receive_renewal_amount` (`L3606`), `cb_service_renew_pick` (`L3648`), `_process_renewal_order` (`L3463`), `cb_pay_*_renewal` (`L3704-3854`), `receive_customgw_phone_renewal` (`L3879`), `receive_renewal_receipt` (`L3919`) (`T050kf`–`T050kk`) with only the existing service's parent product/origin marked | Shared (Astra `findings.tsv:45-57` + Neon Gap 4b) |
| **Batch 104** | **P10** (`T050-CG-P10`) | **CLOSED** | Admin stock-add & non-owner pending-order review: `admin_panel/server.py:3253` `api_add_configs`, `handlers_admin.py:1286,1303,1317` (`cb_admin_add_configs`, `cb_pick_product_for_configs`, `process_add_configs`), and `handlers_admin.py:1740,1751` (`cb_admin_pending_orders`, `cb_view_order` for legacy staff lacking main-owner composite payment authority, preserving owner manual-payment exception) | Astra `findings.tsv:10-15` (+ Neon scope note) |
| **Batch 105** | **P11** (`T050-CG-P11`) | **CLOSED** | Extra-gateway pre-migration schema compatibility & multi-item `request_text`: all 19 `P27–P32` SQL/payment/user/admin callers (`database.py:5485-5520`, `extra_gateway_payment.py:141,243,332,359,371,392`, `extra_gateway_user.py:69,87,101`, `extra_gateway_admin.py:89,94,236,274,296`) verified on a native pre-discriminator DB lacking `products.service_kind` (SC-012) AND with secondary composite items in compact `reseller_requests.request_text` + optional `reseller_requests.service_kind` | Astra `findings.tsv:84-102,153-171` |
| **Batch 105** | **P12** (`T050-CG-P12`) | **CLOSED** | Provider multi-item `request_text` across all 37 `_p34_blocked_invoice` callers: user status (`handlers_user.py:334,923,960,997`), admin check (`handlers_admin.py:2194,2370,2563`), Mini App signed webhooks/IPN/status/custom-return (`miniapp/server.py:2611,2636,3224,3340,3351,3397`), DB maintenance (`database.py:5126-5387`), and admin list/view/cancel callbacks (`handlers_admin.py:2039-2592`) for `kind="reseller_request"` with legacy primary `supply_product_id` and composite secondary item in compact `request_text` + optional `reseller_requests.service_kind` | Shared (Astra `findings.tsv:103-139` + Neon Gap 7) |
| **Batch 106** | **P13** (`T050-CG-P13`) | **CLOSED** | Renewal originating purchase `target["order_id"]` & webhook custom-product associations: originating same-owner purchase `orders` row across `renewal_engine.py:20` `execute_renewal`, manual review (`cb_order_approve`/`cb_order_reject`, `api_approve_order`/`api_reject_order`), Mini App webhooks (`api_abangateway_webhook:1952`, `api_blupal_webhook:2226`, `api_plisio_webhook:3463` — including custom-product on custom purchases/renewals before verifier/log effects), and shared invoice/maintenance/admin selector bindings (`P33–P47`) | Astra `findings.tsv:9,183-185,190-237` |
| **Batch 106** | **P14** (`T050-CG-P14`) | **CLOSED** | (a) Bulk expiry/purge TOCTOU tests on `P40/P42/P44/P46` (`findings.tsv:145-152`), (b) explicit sanitized exclusion diagnostics on silent mixed-list filters (`P27` SQL `NOT EXISTS`, `_show_my_orders_list`, `cb_account_orders`, `cb_my_orders_back`, `cb_service_renew_start`, `reseller_panel_open`, `_resreq_ask_supply_product`, `cb_admin_random_cfg`; `findings.tsv:172-178,186-189`), and (c) `handlers_admin.py:3446-3469` `cb_admin_referral_freeconfig_product`/`cb_admin_referral_freeconfig_setprod` (Neon referral free-config reward hooks) | Astra `findings.tsv:145-152,172-178,186-189` + Neon note |

---

## Closed Packets Detail

### Batch 100 — Closed Packets (P1 & P2)

- **P1 (`T050-CG-P01`) — CLOSED**:
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P01.md`
  - Tests:
    - `tests/integration/test_composite_t051_auto_renewal_native_sql.py` (20 cases: 7 pass + 13 declared missing-T051; orchestrator-written sensitive wallet/auto-renew suite)
    - `tests/integration/test_composite_t051_reminder_connect_native_sql.py` (68 cases: 20 pass + 48 declared missing-T051; coder `antigravity/gemini-4-hydrogen` `thought_level=xhigh`, round 1 + orchestrator fixture-unmasking review fixes)
  - Campaign evidence: runner `5b46fd3e12c5443d9ee8082966a89097` (`188/188` reference pass including T050b & T018, `52/52` valid rule-based kills, `0` survivors, `0` invalid; prior run `fa31b2d41c0a4502b19dcdf343d8f1fe` excluded with zero credit after catching quantity-1 forward-order masking).
  - Closes `findings.tsv:2-8` + Neon Gap 1 (`database.py:6147,6170,6214,6236,6314,6330,7204`, `renewal_reminders.py:32,106,132,189,215`, `connect_alerts.py:47,115`).

- **P2 (`T050-CG-P02`) — CLOSED**:
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P02.md`
  - Tests:
    - `tests/integration/test_composite_card_expiry_sql_guards.py` (25 cases: 10 pass + 15 declared missing-T052; orchestrator-written sensitive money/payment/authority suite)
  - Campaign evidence: runner `f57d2f2885da4ef38cacc01d3585dbed` (`199/199` reference pass including T023 & T029, `28/28` valid rule-based kills, `0` survivors, `0` invalid; prior run `e9acfa94ec4d44879b123fc4eb0d7401` excluded with zero credit after catching cross-owner masking in `wallet_kind_collision`).
  - Closes `findings.tsv:140-144` + Neon Gap 3 (`database.py:6055`, `handlers_user.py:334`, `miniapp/server.py:3340,3351`, `card_to_card_payment.py:119`).

- **Batch 100 Complete 8-Partition Offline Suite**:
  - Runner `8a0f1c2eb2844513aa3b10174b1ca802` (`shopvpn-batch100-p02-full.service`, `NOFILE=1048576` on all 8 partitions, `source_changed: false`, `runtime_stable: true`, `scratch_cleaned: true`).
  - Collection: `21,835` unique tests (`ids_sha256 = 13669d9158a975a7edf459792407760c29ece7c47825de56560baafa112b39a5`), exact union of `21,722` prior (`e96efceaa4ec66fc82ba534c73de718814234c3175ba4b83b65a8a96369eedea`) + `88` P1 + `25` P2.
  - Outcome: `16,646` passed + `5,189` exact declared missing-T051–T053 failures (`5,113` inherited + `61` P1 + `15` P2), `588/588` characterization passes, `53/53` provider-factory passes, `0` errors, `0` skips.
  - Updated committed failure ledger: `specs/001-composite-subscriptions/briefs/review/T050-CG-P02/offline-failures.json`.

### Batch 101 — Closed Packets (P3 & P4)

- **P3 (`T050-CG-P03`) — CLOSED** (commit `9db5a705ae41529c2a775ef4f69b43825ce43fe7`):
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P03.md`
  - Tests:
    - `tests/integration/test_composite_reseller_supply_native_guards.py` (27 cases: 16 pass + 11 declared missing-T052/T053; orchestrator-written sensitive supply/credit/Mini App auth suite)
    - `tests/integration/test_composite_reseller_fixed_tier_fsm.py` (19 cases: 10 pass + 9 declared missing-T052/T053; coder `antigravity/gemini-4-hydrogen`, `thought_level=xhigh`, round 1, child thread `001-composite-subscriptions-T050-CG-P03-r1`)
  - Campaign evidence: runner `8562351610a741e9bf4b9f6860121722` (`308/308` reference pass including T050e, T050jv-jw, T050jx-jy, T050-R-P04 & T029, `40/40` valid rule-based kills, `0` survivors, `0` invalid; prior runs `d45fbe09ca0f4fbb9d7907824b7c0333` and `9616ef4ced694144aaceaf9158223def` excluded with zero credit, both reviewed & acknowledged).
  - Closes Neon Gap 2 + Astra `findings.tsv:16-18,180-182` (`reseller_auto_provision.py:36,226`, `database.py:2882`, `handlers_user.py:2302,2326,4732,4814,4972`, `miniapp/server.py:470`).

- **P4 (`T050-CG-P04`) — CLOSED** (commit `1c39de932e5aa21504e28e7b884045c6b2b468e2`):
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P04.md`
  - Tests:
    - `tests/integration/test_composite_miniapp_gets_and_reverse_delete.py` (32 cases: 19 pass + 13 declared missing-T052/T053; orchestrator-written sensitive signed auth, non-disclosure, payment-method & destructive bank-delete suite)
  - Campaign evidence: runner `9872d5c8c83346b7a0573a90320f60d4` (`207/207` reference pass including T050i, T050-R-P21, T050-R-P05, T050kp-kq & T029, `34/34` valid rule-based kills, `0` survivors, `0` invalid; prior runs `6e448d2e512540ebb898f82514f38098` and `256580ab2d574d46bfef881342f81a33` excluded with zero credit, both reviewed & acknowledged).
  - Closes Astra `findings.tsv:19-22,179` (`miniapp/server.py:506,565,1356,2959`, `admin_panel/server.py:2632`).

- **Batch 101 Complete 8-Partition Offline Suite**:
  - Runner `e7e9ab4156754e648631818c53167243` (`shopvpn-batch101-p04-full.service`, `NOFILE=1048576` on all 8 partitions, `source_changed: false`, `runtime_stable: true`, `scratch_cleaned: true`, reviewed & acknowledged).
  - Collection: `21,913` unique tests (`ids_sha256 = ddd271344206225a4f04f8876c0b103c5e415cd1344b436bc92e923d32842709`), exact union of `21,835` prior (Batch 100) + `46` P3 + `32` P4.
  - Outcome: `16,691` passed + `5,222` exact declared missing-T051–T053 failures (`5,189` inherited + `20` P3 + `13` P4; `0` changed; `0` stable reason mismatches), `588/588` characterization passes, `53/53` provider-factory passes, `0` errors, `0` skips.
  - Updated committed failure ledger: `specs/001-composite-subscriptions/briefs/review/T050-CG-P04/offline-failures.json` (with `B101-external-evidence-index.json` & `B101-preservation.json`).

### Batch 102 — Closed Packets (P5 & P6)

- **P5 (`T050-CG-P05`) — CLOSED** (commit `56d7f63d257a73a73c8410903faa069c0219d3f5`):
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P05.md`
  - Tests:
    - `tests/integration/test_composite_typed_order_receipt_delivery.py` (56 cases: 29 pass + 27 declared missing-T052/T053; orchestrator-written sensitive payment receipt, signed Mini App auth, wallet topup fallback isolation & subscription-URL secret delivery suite)
  - Campaign evidence: runner `bef1ddd2edad4979a866d62473b7cce4` (`365/365` reference pass including T050m, T050jh-ji, T050jd-je, T050iz-ja, T050c, T017, T029 & T015 characterization, `42/42` valid rule-based kills, `0` survivors, `0` invalid; prior runs `630b415e19714f63a14b82cef1790c76` and `3326a132a7094e7784d2da2641566a76` excluded with zero credit, both reviewed & acknowledged).
  - Closes Astra `findings.tsv:23,82-83` + Neon Gap 5 (`miniapp/server.py:3779`, `handlers_user.py:1560,5127`, `config_delivery.py:133`).

- **P6 (`T050-CG-P06`) — CLOSED** (commit `4198b077ff2fce4b02eae6e785933db5c09cff92`):
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P06.md`
  - Tests:
    - `tests/integration/test_composite_polymorphic_test_source_guards.py` (48 cases: 33 pass + 15 declared missing-T052/T053; orchestrator-written sensitive signed Mini App/admin auth, non-disclosure, irreversible delete/transfer & inactive trial link suite)
  - Campaign evidence: runner `640abd10e1b64f289ccb5507498b13e9` (`448/448` reference pass including T050i, T050j, T050l, T050-R-P21, R35/R36, T050kr-ks, R39, T029, `test_free_test_flow.py` & `test_referral_and_block.py`, `36/36` valid rule-based kills, `0` survivors, `0` invalid, reviewed & acknowledged).
  - Closes Neon Gap 6 (`miniapp/server.py:578,604,756,1151,1319,1356`, `admin_panel/server.py:2731,2791`).

- **Batch 102 Complete 8-Partition Offline Suite**:
  - Runner `f03344bcc8c84c1da3cc061b2eea2beb` (`shopvpn-batch102-p06-full.service`, `NOFILE=1048576` on all 8 partitions, `source_changed: false`, `runtime_stable: true`, `scratch_cleaned: true`, reviewed & acknowledged).
  - Collection: `22,017` unique tests (`ids_sha256 = 43a62a26bd5a6ef7bd7199e025ba97f585c0a3dbb09930ba0309bd733429c919`), exact union of `21,913` prior (Batch 101) + `56` P5 + `48` P6.
  - Outcome: `16,753` passed + `5,264` exact declared missing-T051–T053 failures (`5,222` inherited + `27` P5 + `15` P6; `0` changed; `0` stable reason mismatches), `588/588` characterization passes, `53/53` provider-factory passes, `0` errors, `0` skips.
  - Updated committed failure ledger: `specs/001-composite-subscriptions/briefs/review/T050-CG-P06/offline-failures.json` (with `B102-external-evidence-index.json` & `B102-preservation.json`).

### Batch 103 — Closed Packets (P7 & P8)

- **P7 (`T050-CG-P07`) — CLOSED** (commit `810e2de3449bccf0673766906ad74f61a343d789`):
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P07.md`
  - Tests:
    - `tests/integration/test_composite_ai_parent_resolution_guards.py` (167 cases: 66 pass + 101 declared missing-T053; orchestrator-written sensitive wallet/renewal pricing, credential/subscription-URL/history non-disclosure, access control, irreversible delete/transfer & cross-owner opaque suite)
  - Campaign evidence: runner `3e2e9d0fdf8d4228b535d677d4f39233` (`520/520` reference pass including `T050f/q/s/t/u`, `test_composite_ai_catalog_legacy.py` & `test_legacy_renewal_reminders.py`, `39/39` valid rule-based kills, `0` survivors, `0` invalid; prior runs `d7b5c91afca649f29dde49b5889d6278` and `8740b075264f4b72a563df53c232c7d4` excluded with zero credit, both reviewed & acknowledged).
  - Closes Astra `findings.tsv:58-71` + Neon Gap 4a (`ai_support.py:575,874,925,982-1153`).

- **P8 (`T050-CG-P08`) — CLOSED**:
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P08.md`
  - Tests:
    - `tests/integration/test_composite_telegram_service_and_ai_parent_guards.py` (205 cases: 58 pass + 147 declared missing-T052/T053; orchestrator-written sensitive subscription-URL/QR/links/history secret non-disclosure, wallet renewal debits & auto-renew flags, access cutting/toggling, irreversible delete/transfer & cross-owner opaque suite)
  - Campaign evidence: runner `f3e31f88fe5f455488f921c710636b89` (`732/732` reference pass including `T050jz-ka`, `T050kb-kc`, `T050w`–`T050aa`, `T050km`–`T050kp` & `T013`, `51/51` valid rule-based kills, `0` survivors, `0` invalid, reviewed & acknowledged). Note: historical Nov-7 `T050ab:87` list-rendering expectation predates Nov-17 `T050jz-ka`'s `_show_my_orders_list` composite filtering; both suites preserved untouched in T050 for reconciliation during T052/T053 implementation.
  - Closes Astra `findings.tsv:24-44,72-81` + Neon Gap 4b (`handlers_user.py:2615,2671,2844-3432,5744-6204`).

- **Batch 103 Complete 8-Partition Offline Suite**:
  - Runner `c06cf39a38ad4551955fa5af6a3533e0` (`shopvpn-batch103-p08-full.service`, `NOFILE=1048576` on all 8 partitions, `source_changed: false`, `runtime_stable: true`, `scratch_cleaned: true`, reviewed & acknowledged).
  - Collection: `22,389` unique tests (`ids_sha256 = a93cd19068c37e350fdceb942797b0eec43df80bcb210f1dc13617f0f4a8c43f`), exact union of `22,017` prior (Batch 102) + `167` P7 + `205` P8.
  - Outcome: `16,877` passed + `5,512` exact declared missing-T051–T053 failures (`5,264` inherited + `101` P7 + `147` P8; `0` changed; `0` stable reason mismatches), `588/588` characterization passes, `53/53` provider-factory passes, `0` errors, `0` skips.
  - Updated committed failure ledger: `specs/001-composite-subscriptions/briefs/review/T050-CG-P08/offline-failures.json` (with `B103-external-evidence-index.json` & `B103-preservation.json`).

### Batch 104 — Closed Packets (P9 & P10)

- **P9 (`T050-CG-P09`) — CLOSED** (commit `447e4179bf453ea0e36bfd20e4e0cde8972870be`):
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P09.md`
  - Tests:
    - `tests/integration/test_composite_telegram_renewal_parent_guards.py` (217 cases: 40 pass + 177 declared missing-T052/T053; orchestrator-written sensitive renewal pricing/early-discount, wallet debits/refunds, automated card/crypto/gateway/customgw invoices, manual full-renewal exception vs NG-02 standalone add-ons, receipt linkage & cross-owner opaque suite)
  - Campaign evidence: runner `e103272d2b61449ab5a75bbe755d914f` (`588/588` reference pass including `T050kd-ke`, `T050kf-kg`, `T050kh-ki`, `T050kj-kk`, `T014` & `T018`, `48/48` valid rule-based kills, `0` survivors, `0` invalid; prior runs `049ab2e1395a4ac680c371233fcf09df` and `a9d3de16e41945b889be2e3ebe258819` excluded with zero credit, both reviewed & acknowledged).
  - Closes Astra `findings.tsv:45-57` + Neon Gap 4b (`handlers_user.py:3463,3545,3606,3648,3704-3854,3879,3919`).

- **P10 (`T050-CG-P10`) — CLOSED**:
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P10.md`
  - Tests:
    - `tests/integration/test_composite_admin_stock_and_staff_review_guards.py` (78 cases: 34 pass + 44 declared missing-T052; orchestrator-written sensitive web/Telegram admin role authority, bank config-link & payment receipt secret non-disclosure, and FR-005/FR-014 main-owner manual-payment review exception suite)
  - Campaign evidence: runner `46459195d8c94c6eabff37ac82559427` (`159/159` reference pass including `T013`, `T014` & `T015`, `39/39` valid rule-based kills, `0` survivors, `0` invalid, reviewed & acknowledged).
  - Closes Astra `findings.tsv:10-15` (`admin_panel/server.py:3253`, `handlers_admin.py:1286,1303,1317,1740,1751`).

- **Batch 104 Complete 8-Partition Offline Suite**:
  - Runner `92ace1c060504a458678a34e796eec5d` (`shopvpn-batch104-p10-full.service`, `NOFILE=1048576` verified on all 8 partitions, `source_changed: false`, `runtime_stable: true`, `scratch_cleaned: true`, reviewed & acknowledged).
  - Collection: `22,684` unique tests (`ids_sha256 = 4120c8d134d2f0c4b67b8e14e6056b192f10aded86ee70ede5131140bd84f42c`), exact union of `22,389` prior (Batch 103) + `217` P9 + `78` P10.
  - Outcome: `16,951` passed + `5,733` exact declared missing-T051–T053 failures (`5,512` inherited + `177` P9 + `44` P10; `0` changed; `0` stable reason mismatches), `588/588` characterization passes, `53/53` provider-factory passes, `0` errors, `0` skips.
  - Updated committed failure ledger: `specs/001-composite-subscriptions/briefs/review/T050-CG-P10/offline-failures.json` (with `B104-external-evidence-index.json` & `B104-preservation.json`).

### Batch 105 — Closed Packets (P11 & P12)

- **P11 (`T050-CG-P11`) — CLOSED** (commit `c053455cb063ef6051f2bed60ca47d2ddc47d037`):
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P11.md`
  - Tests:
    - `tests/integration/test_composite_extra_gateway_premigration_and_multiitem.py` (134 cases: 88 pass + 46 declared missing-T052/T053; orchestrator-written sensitive extra-gateway payment invoice, Stars settlement, payer/admin authority & secret non-disclosure suite across all 19 callers on native pre-migration, real migrated v1, and optional `reseller_requests.service_kind` schemas)
  - Campaign evidence: runner `7124ffd7bb14482b9472aa7000bb909f` (`428/428` reference pass including all 6 prior `P27–P32` suites + `T023`/`T026`/`T030` characterization, `89/89` valid independent rule-based kills, `0` survivors, `0` invalid; prior run `12bcaaa0cd134fdb8ef67c0dce0dd3c6` excluded with zero credit after catching SQLite rollback-on-exception equivalence in `sql_cancel_late_delete`, both reviewed & acknowledged).
  - Closes Astra `findings.tsv:84-102,153-171` (`database.py:5485-5520`, `extra_gateway_payment.py:141,243,332,359,371,392`, `extra_gateway_user.py:69,87,101`, `extra_gateway_admin.py:89,94,236,274,296`).

- **P12 (`T050-CG-P12`) — CLOSED**:
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P12.md`
  - Tests:
    - `tests/integration/test_composite_provider_multiitem_request_text.py` (185 cases: 111 pass + 74 declared missing-T052/T053; orchestrator-written sensitive payment status/verification, signed HMAC/token/initData webhook/return, DB maintenance & admin callback suite covering all 37 `_p34_blocked_invoice` callers on real migrated v1 and optional `reseller_requests.service_kind` schemas)
  - Campaign evidence: runner `459d46b413df4ddb9e4306695e58549c` (`1,064/1,064` reference pass including all 14 prior `P34–P47` suites + `T023`/`T029`/`T031` characterization, `72/72` valid independent rule-based kills across all 37 callers, `0` survivors, `0` invalid; prior run `c8a56b54b18a4635992d97f1ed6cfeaf` excluded with zero credit after adding explicit assertion messages to Mini App zero-effect boundary checks, both reviewed & acknowledged).
  - Closes Astra `findings.tsv:103-139` + Neon Gap 7 (`handlers_user.py:334,923,960,997`, `handlers_admin.py:2039-2592`, `miniapp/server.py:2611,2636,3224,3340,3351,3397`, `database.py:5126-5387`).

- **Batch 105 Complete 8-Partition Offline Suite**:
  - Runner `a3a2b3b81cb44fe6b8c999e061707c04` (`shopvpn-batch105-p12-full.service`, `NOFILE=1048576` verified on all 8 partitions, `source_changed: false`, `runtime_stable: true`, `scratch_cleaned: true`, reviewed & acknowledged).
  - Collection: `23,003` unique tests (`ids_sha256 = 9265b605a9286d5023dc382ea1190203116b3b2665505188d926e200cf84425d`), exact union of `22,684` prior (Batch 104) + `134` P11 + `185` P12.
  - Outcome: `17,150` passed + `5,853` exact declared missing-T051–T053 failures (`5,733` inherited + `46` P11 + `74` P12; `0` changed; `0` stable reason mismatches), `588/588` characterization passes, `53/53` provider-factory passes, `0` errors, `0` skips.
  - Updated committed failure ledger: `specs/001-composite-subscriptions/briefs/review/T050-CG-P12/offline-failures.json` (with `B105-external-evidence-index.json` & `B105-preservation.json`).

### Batch 106 — Closed Packets (P13 & P14) & Final T050 Closure

- **P13 (`T050-CG-P13`) — CLOSED** (commit `5ee4aca015715b7f0ebe15c9ff6efa4a3038c924`):
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P13.md`
  - Tests:
    - `tests/integration/test_composite_renewal_origin_and_webhook_guards.py` (228 cases: 118 pass + 110 declared missing-T051/T052/T053; orchestrator-written sensitive renewal execution, signed Mini App webhook/HMAC/initData, manual review wallet-refund, order-invoice, provider status, DB maintenance & admin callback suite covering all 52 callers on real migrated v1 and optional `custom_config_products.service_kind` schemas)
  - Campaign evidence: runner `44231b611ada45e7acd751b943ac6f07` (`1,161/1,161` reference pass including 14 prior dependent/characterization suites `P25`, `P26`, `T050d`, `T050cb/cc`, `T050hl-hm`, `T050hp-hq`, `T050gv-gw`, `P33`, `P12`, `T015`, `T018`, `T023`, `T029`, `T031`; `100/100` valid independent rule-based kills, `0` survivors, `0` invalid; prior runs `0625563bb1834d95a935c8c26971eb67` and `e106ab2e90cf49e39b8899ded8740747` excluded with zero credit, all reviewed & acknowledged).
  - Closes Astra `findings.tsv:9,183-185,190-237` (52 rows: `renewal_engine.py:20`, `miniapp/server.py` 3 webhooks + 7 P33 routes + 6 P37–P39 routes, `admin_panel/server.py` 2 manual review routes, `handlers_admin.py` 2 manual review + 15 provider callbacks, `handlers_user.py` 4 status callbacks, `database.py` 12 maintenance methods).

- **P14 (`T050-CG-P14`) — CLOSED**:
  - Brief: `specs/001-composite-subscriptions/briefs/T050-CG-P14.md`
  - Tests:
    - `tests/integration/test_composite_hardening_toctou_diagnostics_referral.py` (50 cases: 26 pass + 24 declared missing-T052/T053; orchestrator-written sensitive concurrency/TOCTOU bulk maintenance, secret non-disclosure in mixed-list exclusion diagnostics across Telegram & extra-gateway SQL callers, and senior-admin referral free-config reward product configuration hook suite)
  - Campaign evidence: runner `ba17115b09224ea784e6f4d4be70d571` (`610/610` reference pass including `P40/P42/P44/P46`, `P27`, `T013`, `T021`, `T023`; `48/48` valid independent rule-based kills, `0` survivors, `0` invalid; prior runs `54d6900d511f4ba9baf073f35dba6248`, `672447f86a12444fb3c89dca0a0f5132`, `475621d5dc914d58b052a550d6839580` excluded with zero credit, all reviewed & acknowledged).
  - Closes Astra `findings.tsv:145-152,172-178,186-189` (19 rows) + Neon referral free-config reward hooks (`handlers_admin.py:3446-3469`).

- **Batch 106 Complete 8-Partition Offline Suite & Final T050 Closure**:
  - Runner `51639aed86cc4d2c9b688d3c83b28dca` (`shopvpn-batch106-p14-full.service`, `564.539s`, `NOFILE=1048576` verified on all 8 partitions, `source_changed: false`, `runtime_stable: true`, `scratch_cleaned: true`, reviewed & acknowledged).
  - Collection: `23,281` unique tests (`ids_sha256 = a245a21808a57e20c0b10206120622ccb86ae6799332b55bad81fab154550de0`), exact union of `23,003` prior (Batch 105) + `228` P13 + `50` P14.
  - Outcome: `17,294` passed + `5,987` exact declared missing-T051–T053 failures (`5,853` inherited + `110` P13 + `24` P14; `0` changed; `0` stable reason mismatches), `588/588` characterization passes, `53/53` provider-factory passes, `0` errors, `0` skips.
  - Final committed T050 failure ledger: `specs/001-composite-subscriptions/briefs/review/T050-CG-P14/offline-failures.json` (with `B106-external-evidence-index.json` & `B106-preservation.json`).
  - **T050 closure**: **0 remaining combined T050 audit gaps** across all 236 rows of Astra `findings.tsv` and all Neon independent audit items; `T050` marked `[X]` in `specs/001-composite-subscriptions/tasks.md` while `T051`, `T052`, and `T053` remain unchecked `[ ]` with zero production code edits.

---

## Preserved Scope Boundaries & Non-Waived Disclosures

- **Explicitly outside T050**: `T192`, `T211–T214`, broader owner-web/admin-MiniApp non-T050 routes (including `admin_panel/server.py:_notifier_loop` / `_check_stuck_gateway_payments`), live/real-panel/payment/Telegram/E-001–E-005/G-P/release gates.
- **Preserved legacy behaviors & exceptions**: characterized legacy defects, approved manual composite payment exceptions (`FR-005`/`NG-01`), and all 17 untracked exclusion files + 12,002 restored files + batch 88–106 external evidence indexes.
- **Unwaived historical disclosures retained**: SQLite retained DB/WAL/SHM FD lifetime concern, earlier RepositoryBusy/timeout/SIGTERM provenance (`UNKNOWN`), reconstructed historical summary hash. Offline evidence never lifts live or G-P gates.
- **Next recommended task**: **T051** (implement `service_kind` dispatch guards in `renewal_engine.py`, `renewal_reminders.py`, `connect_alerts.py`, and `stock_alerts.py`, followed by `T052` and `T053`, against the settled `T050` suite of `23,281` tests / `5,987` exact declared missing-T051–T053 failures).
