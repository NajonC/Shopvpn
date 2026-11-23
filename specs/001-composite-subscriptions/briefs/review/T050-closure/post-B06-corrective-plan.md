# Corrective test plan after B06

**70 families cover 126 distinct primary callers.** The proposed order has 47 packets in 24 sequential batches. T050 remains open. Numbers in this ledger are local to this plan. [Machine-readable membership and evidence](post-B06-corrective-plan.json) · [Planning review](post-B06-planning-review.md)

## Findings and dispositions

**1. T050/T052, FR-081, NG-01** (1 caller bindings). GAP-01 observes an explicit delta. C01 submits the sibling in wanted, so a submitted-ID preflight passes that reference campaign. Planned families: R09.

**2. T050/T052/T053, FR-005/081, NG-01** (39 caller bindings). Original16 tests supply_product_id and independently marked requests in payment/phone/receipt. Direct SQL, inline webhook and settlement campaigns select one product. P03’s encoded-list approval is web only; P04 WEB and P08 DEDICATED already refuse the later product. Their request-only marker remains untested. P04 Telegram, P05, P06, P07 and P09 select the primary. Creation and later resumed work commit independently. Planned families: R10, R11, R12, R13, R14, R15, R16, R17, R18, R19, R20, R21, R22, R23, R24, R25, R26, R27, R28, R29, R30, R31, R32.

**3. T050/T053, FR-005** (4 caller bindings). T050h/i/j/k enforce a valid signed request and zero auth writes on refusal. P10/P11 use real authentication but snapshot only after the upsert. Their business assertions remain evidence. Planned families: R06, R07, R08.

**4. T050/T053, FR-005, NG-01** (2 caller bindings). P10 uses one active category and an inactive decoy. Its inventory fixture gives the configured selector seven units. CATG runs inside each category iteration; OVERG scans positive inventory, although the response independently returns supply.product_id. Planned families: R06, R07.

**5. T050/T052/T053, FR-005/081** (16 caller bindings). P11 fetches _cfg but tests only _order/_product. T050i collects orders, customs and returned rows but omits the bank config selected via link and the separate custom_config_products row. T050j/k and original35/36 follow the ordinary parent catalog association. Original34 establishes that an owned bank config discriminator can be projected independently. Planned families: R08, R33, R34, R35, R36, R37, R38, R39.

**6. T050/T051/T052, FR-014/081** (4 caller bindings). T050a marks the order; T050bh covers the direct pool target; bd-be covers custom target at a gateway finalizer. T050d prepares order and ordinary product, marking the order for custom/renewal. Registered Telegram approval has separate custom purchase, pool and custom renewal observations in bz-ca, bx-by and cb-cc. Planned families: R40, R41, R42.

**7. T050/T052/T053, FR-005/081** (39 caller bindings). T050h resolves signed pending order and ordinary product. P12 resolves order/catalog or topup. T050at–aw exercise custom status. Admin bn–bu add ordinary catalog and pool product at Aban/BluPal, but pool lookup does not test the target discriminator. fv–fw, fz–ga, gb–gc, gd–ge and the extra order-alias references resolve a different association. A same-number collision in those controls leaves the actual fixed request untouched. Planned families: R43, R44, R45, R46, R47, R48, R49, R50, R51, R52, R53, R54, R55, R56, R57, R58, R59, R60, R61, R62.

**8. T050/T052, FR-081** (24 caller bindings). Independent provider tables and registered admin functions execute their own SQL or expose controls. Prior extra-admin cz–da/dd–de/df–dg/dh–di and C20 check do not bind any of the twelve list/view/cancel callbacks. T052 names handlers_admin delete and fulfillment. An actionable control selects its deletion/verification target and list refresh runs destructive housekeeping. Scope ends at these effects. Planned families: R63, R64, R65, R66, R67, R68, R69, R70.

**9. T050, FR-081, SC-012** (10 caller bindings). Database._connect sets row_factory=sqlite3.Row. get_products returns fetchall and get_order/get_product return fetchone. P09 COND, P10 CATG/QUOTEG/OVERG and P11/P12 COND call .get on those rows. Their successful unmarked fixtures use dict(row). A projected pass remains evidence for that projection alone. Planned families: R01, R02, R03, R04, R05.

## Acceptance at every entry

1. Each primary key is (caller, missing selector or effect). A mixed SQL test can own separate row outcomes. Multiple findings on one input share that primary case. Historical controls, helper references and rerun case IDs have zero new primary count. Record actual IDs and exact missing-behavior reasons only after collection.
2. Use the named signed HTTP app, authorized web route, registered callback, directly resumed FSM, real helper or Database method. Keep all unrelated gates valid. Mark just one selected record at a time. For a caller with earlier effects, allow the downstream seam to proceed so it cannot mask admission. On the positive branch delegate to real SQL/handlers, fake only external IO and observe at the time of publication.
3. Single-item refusal is explicit and free of secrets. Preserve prior HTTP code/reason, alert or exception interface. For mixed lists/bulk SQL retain allowed rows with an observable composite exclusion and no composite control or write. For Boolean helpers preserve False and verify explicit refusal at the public boundary. Never change public return types just to carry a reason.
4. Collect exact intended production failures by implementing task; current passes remain passes. Every new/changed case must pass a scratch executable reference derived from actual source. Reuse prior mutations only at unchanged mechanisms; independently exercise missing/late/reason/over-strict and the target/order mutants for each new rule. Require intended failing IDs and assertions; setup errors, 500s, uncaught Row errors, no-ops and timeouts earn no kills.
5. Per accepted packet run the complete offline characterization/unit/contract/integration/acceptance set with network denied, reconcile disjoint collection and exact inherited/changed/new failures and reasons, including all 588 characterization and 53 provider-factory controls. Pin source, tests, reference, mutations and interpreter; review and acknowledge completed runner records. Any material fix requires affected checks again.

The following selectors specify independently missing cases. The family table narrows each rule to the actual selected record and effects.

- **N** — Reference/harness repair only. Leave the selected unmarked getter results native, verify sqlite3.Row at the admission boundary. Existing projected composite negatives stay. Replace .get and membership-on-values with an optional record check, membership in row.keys() and indexed access. Reintroduce dict-only lookup and prove the native path detects the defect; a crash is a reference defect, never a valid guard kill.
- **A** — After validating real tenant initData and selecting only authorized records, refuse before add_or_update_user and business reads/exports. Record auth trace and complete pre-request main/tenant SQL including sqlite_sequence. Legacy calls authenticate exactly once.
- **B** — Owned bank config (assigned_user_id), selected by config ID, returned approved order attachment or matching link. Mark config only, ordinary parents. Signed refusal before auth write, deletion, fetch or publication. Keep foreign/sibling config intact.
- **C** — Owned custom_configs.product_id refers to custom_config_products. Mark that row alone, valid actor and legacy/absent order. Permit numeric collision in ordinary products and legacy null custom product. Signed admission before upsert, owner-web admission after permission and before its own effect.
- **I** — Fixed replacement write set is owned existing IDs union submitted IDs. Negative adjustment for omitted positive balance participates. GAP-01 is one explicit delta. C01 PATCH_G only tests normalized submitted IDs.
- **L** — Legacy primary and one later composite product in real compact request_text emitted by _provision_reseller_tier. Only fixed_product in the selected stored request. Primary-only admission is the specific omission. Reuse existing own-request marker where accepted.
- **M** — Selected fixed request itself marked, all its selected products ordinary. Product-only gate fails. Later-item refusal already accepted at this entry.
- **LM** — Two independent negatives: legacy primary plus later composite in authentic compact request; marked fixed request alone with ordinary products. C03–C16 product-only references and primary-only fixtures cannot distinguish both.
- **T** — Ordinary order, custom_product_id in custom_config_products for new custom orders; renewal_target_kind/id in owned custom or pool service namespace, its own discriminator or its selected product. Direct engine addition is custom only. Admit valid composite manual review/full renewal to its approved interface outside legacy provision/refund.
- **X** — Invoice.kind=reseller_request and ref_id selects a real fixed request whose selected supply product is composite. Use one primary product to isolate typed resolution. An order of the same number is unrelated; preserve a permitted request with an unrelated composite order and a wallet_topup with a colliding ref. Older extra alias controls select other kinds or guard order only.
- **O** — Owned pending order ID from signed route, independently marked custom product or owned renewal service via renewal_target_kind and typed target/product. Ordinary product may be sentinel. Cover one signed binding per actual handler; reuse resolver controls across identical calls, isolate bypass of each binding.
- **V** — Invoice kind controls lookup: order selects custom product or owned renewal target/target product by kind, reseller_request selects fixed request/product, wallet_topup bypasses unrelated order. Keep ordinary parents, positive user/tenant/callback/signature and matched provider invoice. Exercise independently missing selections only; use prior custom and pool-product controls where already observed.
- **H** — Provider table and invoice ID select typed associated order/service. One directly composite selected order suffices for the provider guard; numeric wallet collision stays permitted. Bulk UPDATE/DELETE select additional eligible rows independently of the viewed/cancelled ID. Real SQL plus mixed ordinary/composite eligibility; do not multiply typed associations across providers.

## Mutation acceptance by selector

Apply each protocol independently at every named caller. The family’s permitted-path oracle supplies its argument, state, recipient and ordering mutations. The bulk-SQL rules apply only to queries that select affected rows.

- **N** — Restore dict-only admission lookup in each branch and require native compatibility assertion to distinguish it. Remove the native pass-through in the fixture and require a row-type assertion to detect the substitution. Retain projected refusal, strictness, ordering and exact positive mutations of the named reference.
- **A** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. At signed routes mutate pre-upsert admission to post-upsert; the users/sequence snapshot must distinguish even an otherwise identical 403.
- **B** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. At signed routes mutate pre-upsert admission to post-upsert; the users/sequence snapshot must distinguish even an otherwise identical 403.
- **I** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. Restore PATCH_G submitted-only loop, debit the wrong reseller, reverse the sign, or audit before the adjustment.
- **L** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it.
- **M** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it.
- **LM** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. Remove the request discriminator and compact second ID independently; neither negative may rely on the other.
- **C** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. At signed routes mutate pre-upsert admission to post-upsert; the users/sequence snapshot must distinguish even an otherwise identical 403. Replace typed lookup with ordinary catalog/order or the other target namespace; collide numeric IDs in a permitted control. Break an independent binding without disabling its downstream guard.
- **T** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. Replace typed lookup with ordinary catalog/order or the other target namespace; collide numeric IDs in a permitted control. Break an independent binding without disabling its downstream guard.
- **X** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. Replace typed lookup with ordinary catalog/order or the other target namespace; collide numeric IDs in a permitted control. Break an independent binding without disabling its downstream guard.
- **O** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. At signed routes mutate pre-upsert admission to post-upsert; the users/sequence snapshot must distinguish even an otherwise identical 403. Replace typed lookup with ordinary catalog/order or the other target namespace; collide numeric IDs in a permitted control. Break an independent binding without disabling its downstream guard.
- **V** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. Replace typed lookup with ordinary catalog/order or the other target namespace; collide numeric IDs in a permitted control. Break an independent binding without disabling its downstream guard.
- **H** — Per caller omit the selected predicate, move it past the first effect, suppress the composite reason, and block its permitted sibling. Compare exact selected ID/owner, status/quantity/payload and publication order at the first-effect boundary. In a bulk selection, drop only the exclusion from the UPDATE/DELETE or filter after LIMIT; require mixed-row assertions to detect it. Preserve call counts while publishing success before DELETE or refreshing before housekeeping. For a query compare actual rows and statuses, including the ineligible sibling.

## Family ledger in execution order

Read each caller with the selector, first effect and the cited baseline packet. The evidence index links the precise assertion and executable reference files. Bracketed numbers identify the finding for that binding.

### R01 · Native fixed-product termination

P01 · selector N. Use P09 fixed lifecycle success at each registered FSM/callback. Preserve requester/admin state, reject reason, attribution and publication order.

- [cb_resreq_reject](../../../../../handlers_admin.py) (line 6026, finding 9). state.update_data(resreq_reject_id=request_id,resreq_reject_status='rejected'). Reuse T050lk-ll-P09. Owner: reference only, expected native legacy pass on production.
- [cb_resreq_payreject](../../../../../handlers_admin.py) (line 6080, finding 9). state.update_data(resreq_reject_id=request_id,resreq_reject_status='payment_rejected'). Reuse T050lk-ll-P09. Owner: reference only, expected native legacy pass on production.
- [process_resreq_reject_reason](../../../../../handlers_admin.py) (line 6094, finding 9). state.clear(). Reuse T050lk-ll-P09. Owner: reference only, expected native legacy pass on production.
- [cb_resreq_admin_cancel](../../../../../handlers_admin.py) (line 6352, finding 9). admin_cancel_reseller_request(request_id,call.from_user.id). Reuse T050lk-ll-P09. Owner: reference only, expected native legacy pass on production.

Run P09 test_termination with the product projection bypassed for one allowed state per entry. Reject/payreject store the selected ID and distinct terminal statuses, then prompt the senior admin. Resumed reason clears admin state before persistence; cancel clears only the affected requester. A wrong chat ID with the same number of sends must fail.


### R02 · Native customer GETs

P02 · selector N. Run P10 catalog using native get_products and quote/overview using native get_product. Keep stock counts, quantity-two discount and positive owned inventory export.

- [api_catalog](../../../../../miniapp/server.py) (line 1118, finding 9). count_available_configs(p.id). Reuse T050lm-ln-P10. Owner: reference only, expected native legacy pass on production.
- [api_tier_quote](../../../../../miniapp/server.py) (line 1690, finding 9). get_tier_price_info(tg_id,product.price,max(1,quantity)). Reuse T050lm-ln-P10. Owner: reference only, expected native legacy pass on production.
- [api_reseller_overview](../../../../../miniapp/server.py) (line 470, finding 9). read selected inventory name/quantity for export. Reuse T050lm-ln-P10. Owner: reference only, expected native legacy pass on production.

Use actor 5001; catalog counts selected and sibling, quote uses (5001,12000,2), total 24000 and discount 3600. Fixed overview returns owned selected quantity 7, configured ID and existing sales/log fields. Verify the native rows survive through the reference’s own discriminator read.


### R03 · Native bank delete

P02 · selector N. Run P11 owned DELETE with both order and product returned by SQLite. Observe selected removal and only its empty order hidden.

- [api_delete_order_config](../../../../../miniapp/server.py) (line 565, finding 9). delete_owned_config(config_id,tg_id). Reuse T050lo-P11. Owner: reference only, expected native legacy pass on production.

Use test_bank_delete native unmarked: exactly one upsert, delete_owned_config(cfg,5001) once, response {'status':'ok'}, only selected config disappears and selected empty order is hidden. Foreign config/visible sibling retained.


### R04 · Native verified Noapay

P03 · selector N. P12 native order and product through verifier, selected token, claim, allocation, delivery to buyer and final admin result.

- [cb_check_noapay_invoice](../../../../../handlers_admin.py) (line 2563, finding 9). positive callback acknowledgment before try_verify_and_finalize(db,invoice). Reuse T050lp-lq-P12. Owner: reference only, expected native legacy pass on production.

Run the P12 paid-order branch: selected token -> completed invoice -> claim_order -> take_unused_configs(pid,5001,1) -> approve_order with its config ID -> buyer link -> admin 9001 result. Retain topup as reused control.


### R05 · Native signed IPN

P03 · selector N. P12 native order/product in reopened tenant database. Preserve selected payment ID string 7351 and confirmed status, sibling and main store.

- [api_nowpayments_ipn](../../../../../miniapp/server.py) (line 2611, finding 9). merge_extra_invoice_meta(selected.id, payment_id as str and payment_status). Reuse T050lp-lq-P12. Owner: reference only, expected native legacy pass on production.

Reopened tenant merges {'payment_id':'7351','payment_status':'confirmed'} into the matching invoice while preserving price_usd, keep and sibling invoice; no status transition/main-store write.


### R06 · Signed catalog and quotation

P04 · selector A. Catalog must preflight the whole active selection before the first stock count or auth write. Put legacy in first active category and composite in second. Inactive decoy remains permitted. Quote uses selected existing product, real quantity 2 and actor 5001.

- [api_catalog](../../../../../miniapp/server.py) (line 1118, finding 3/4). add_or_update_user from verified initData, then first active legacy stock count. Reuse T050lm-ln-P10. Owner: T053.
- [api_tier_quote](../../../../../miniapp/server.py) (line 1690, finding 3). same upsert, then quantity-based price calculation. Reuse T050lm-ln-P10. Owner: T053.

Check both real GET bindings after signature. For two legacy active categories, count each selected product once in displayed order; switching only the later product to composite leaves count trace empty. Quote quantity two keeps total_after=20400 and percent=15.


### R07 · Signed configured supply

P04 · selector A. Use tenant owner, fixed supply.product_id composite with no positive balance and different positive legacy inventory. Check both databases before auth, no inventory item or configured ID export. Permit volume credit and zero-stock ordinary fixed selector.

- [api_reseller_overview](../../../../../miniapp/server.py) (line 470, finding 3/4). tenant auth upsert, then configured fixed_product_id and positive owned inventory publication. Reuse T050lm-ln-P10. Owner: T053.

With a configured ordinary zero-balance selector, return its fixed_product_id and only the different owned positive item's id/name/qty. Swap in another tenant's positive composite and require successful owned overview. On refusal both main and tenant dumps equal their pre-request snapshots.


### R08 · Signed owned bank deletion

P05 · selector B. Add config-only marker with ordinary associated order and product. Recheck accepted parent negatives against pre-request SQL including sequence. Legacy delete_owned_config(config_id,tg_id) precedes hiding only the emptied order.

- [api_delete_order_config](../../../../../miniapp/server.py) (line 565, finding 3/5). auth upsert, then delete_owned_config(config_id,tg_id). Reuse T050lo-P11. Owner: T053.

Validate P11 order-only/product-only negatives and new config-only negative against the same before-request baseline. No call to delete_owned_config. Permitted path still executes (cfg,5001), not sibling/foreign ID.


### R09 · Replacement inventory

P06 · selector I. Submit profile and fixed items with only legacy IDs. Omit owner's positive composite balance of 5. Refuse before profile/status/model. For omitted ordinary balance expect delta -5 to zero, exact owner/product/admin log and final reseller_level2_edit audit; unchanged other owner with same product. Compare deltas as a set because source iterates set union.

- [api_edit_reseller](../../../../../admin_panel/server.py) (line 4154, finding 1). update_user_profile(tg_id,first_name=body.owner_name), then status and model. Reuse T050kw-kx. Owner: T052.

Use same-name/ID scenarios with valid owner_name/enabled and panel. Positive omitted ordinary 5 -> 0 produces exactly one -5 delta for that owner and actor; listed unchanged sibling has no credit log. Mutate target-current to current-target and snapshot audit after the last adjustment.


### R10 · Selected request SQL

P07 · selector L. Enter actual conditional UPDATE for awaiting_payment_review/manual and awaiting_payment/gateway. Composite later item prevents transition/tier switch. Retain original request-marker and repeat controls.

- [approve_reseller_request_payment](../../../../../database.py) (line 7912, finding 2). conditional request UPDATE with reviewed_by=admin_id. Reuse T050ej-ek. Owner: T052.
- [complete_reseller_request_gateway_payment](../../../../../database.py) (line 7940, finding 2). conditional request UPDATE with no reviewer. Reuse T050eh-ei. Owner: T052.

Use fixed-tier request advancing to awaiting_bot_info. Manual SQL records reviewed_by=admin_id, gateway SQL leaves reviewer alone. At switch_agent_tier(req.user_id,req.tier_code) the selected status is already committed. Sibling and second invocation retain accepted behavior.


### R11 · Web stored fulfillment

P08 · selector M. C05 already admits later-list selector. Add marked request with legacy items before settings/registration, credit, log, completion and notices. Keep WEB primary-only allocation characterization.

- [_finalize_no_bot_reseller_request_web](../../../../../admin_panel/server.py) (line 4423, finding 2). web registration/settings then primary credit/log. Reuse T050ku-kv. Owner: T052.

For allowed WEB row check owner registration, settings, primary set_reseller_product_credit(owner,primary,quantity,admin_id=reviewer,reason containing request ID), completion then notifications. Keep second grant/log absent in the accepted compact fixture.


### R12 · Telegram stored fulfillment

P08 · selector LM. C09 reads primary only. Both selectors before registration/credit or completion publication. Preserve actor, primary quantity and admin/requester messages.

- [_finalize_no_bot_reseller_request](../../../../../handlers_admin.py) (line 6208, finding 2). Telegram registration/settings then primary credit/log. Reuse T050ku-kv. Owner: T052.

For allowed Telegram no-bot row observe exact selected quantity/owner/reviewer log and completion request ID before owner/admin publication. A primary-only negative decoder or swapping owner and requester must be detected.


### R13 · Dedicated stored fulfillment

P09 · selector M. C12 already checks nonprimary before provisioning claim. Mark selected request alone before claim, directory/register/settings/grant/completion. Keep DEDICATED primary-only characterization and existing failure ordering.

- [_finalize_dedicated_bot_reseller](../../../../../handlers_user.py) (line 5380, finding 2). claim_reseller_request_finalization(req.id). Reuse T050lg-lh-P08. Owner: T053.

From a clean synthetic path, selected claim precedes directory/registration, tenant settings, start_bot(token,path,owner,is_main_bot=False), primary credit/log and completion(req.id,owner); observe owner/requester/admin at notification. Preserve accepted primary-only compact outcome.


### R14 · Web payment approval

P10 · selector M. C04 list negative already covers web payment approval. Mark request before approve claim, audit, FSM/notice or no-bot dispatch.

- [api_approve_reseller_request_payment](../../../../../admin_panel/server.py) (line 4387, finding 2). approve_reseller_request_payment(request_id,admin.id). Reuse T050ky-kz. Owner: T052.

Allowed POST -> approve_reseller_request_payment(rid,admin.id) -> attributed audit -> dedicated requester FSM/notice or WEB finalizer. A guarded finalizer alone must fail the earlier claim assertion.


### R15 · Telegram payment approval

P10 · selector LM. C08 own callback before claim even when finalizer is permissive. Preserve selected request/admin audit and matching requester transition.

- [cb_resreq_payok](../../../../../handlers_admin.py) (line 6125, finding 2). approve_reseller_request_payment(request_id,call.from_user.id). Reuse T050ky-kz. Owner: T052.

Allowed senior payok uses callback actor and selected rid, audits after SQL, then dedicated FSM/notification or actual Telegram finalizer. Replacing web route coverage with this dispatch would miss the independent callback binding.


### R16 · Web quotation

P11 · selector LM. Pending review to price 12000, selected panel/method/reviewer, customer payment action after audit.

- [api_quote_reseller_request](../../../../../admin_panel/server.py) (line 4339, finding 2). quote_reseller_request for selected pending request. Reuse T050la-lb. Owner: T052.

POST quote with selected rid, panel, 12000, enabled methods and admin ID; read persisted awaiting_payment price/methods at admin audit and at requester payment prompt. Detect wrong reviewer or publication before persistence.


### R17 · Web termination

P11 · selector LM. Enter valid open request, reject/reason or cancel before requester FSM clear, attributed audit and notify_user. Keep awaiting_bot_info cancel path.

- [api_reject_reseller_request](../../../../../admin_panel/server.py) (line 4779, finding 2). reject_reseller_request with selected reason and reviewer. Reuse T050la-lb. Owner: T052.
- [api_cancel_reseller_request](../../../../../admin_panel/server.py) (line 4799, finding 2). admin_cancel_reseller_request before affected FSM clear. Reuse T050la-lb. Owner: T052.

Web reject persists reason and rejected/payment_rejected to selected request then audit and notify selected user. Cancel awaiting_bot_info clears only selected main-bot FSM after admin_cancel before attributed log/notify. Keep open sibling and other FSM unchanged.


### R18 · Telegram review

P12 · selector LM. Enter unclaimed then same-admin claimed request independently; no claim or panel-pick prompt, no FSM request/panel data before admission.

- [cb_resreq_approve](../../../../../handlers_admin.py) (line 5822, finding 2). claim_reseller_request(request_id,admin) before panel prompt. Reuse T050lc-ld. Owner: T052.
- [cb_resreq_panel](../../../../../handlers_admin.py) (line 5845, finding 2). FSM request_id/panel_id then waiting_price. Reuse T050lc-ld. Owner: T052.

Approve claims selected pending row with senior admin then displays panel choices for that ID. Panel callback uses same actor claimant and valid panel, writes selected request/panel and waiting_price before prompt. Change one ID in the keyboard or FSM.


### R19 · Telegram price and method

P12 · selector LM. Resume price message and method toggle/confirm independently; before resreq_price, method selection, quote/status, clear and actionable notice.

- [process_resreq_price](../../../../../handlers_admin.py) (line 5863, finding 2). FSM resreq_price before method menu. Reuse T050lc-ld. Owner: T052.
- [cb_resreq_payment_methods](../../../../../handlers_admin.py) (line 5959, finding 2). toggle resreq_pm_selected or confirmation state.clear before quote SQL. Reuse T050lc-ld. Owner: T052.

Resume waiting_price with 12000; store price before method FSM/menu. Toggle before editing markup; confirmation clears state then quotes using selected ID, price, panel, actor and method list, logs then notifies requester. Move clear before admission on confirmation and omit lookup on toggle independently.


### R20 · Termination prompts

P13 · selector LM. Separate pending_review and awaiting_payment_review bindings before first reject FSM write or reason prompt.

- [cb_resreq_reject](../../../../../handlers_admin.py) (line 6026, finding 2). state.update_data(resreq_reject_id, rejected). Reuse T050lk-ll-P09. Owner: T053.
- [cb_resreq_payreject](../../../../../handlers_admin.py) (line 6080, finding 2). state.update_data(resreq_reject_id, payment_rejected). Reuse T050lk-ll-P09. Owner: T053.

Each callback stores (resreq_reject_id=rid,resreq_reject_status=rejected/payment_rejected), enters waiting_reject_reason then publishes reason prompt. Swap statuses with unchanged prompt count.


### R21 · Termination decisions

P13 · selector LM. Directly resumed reason before admin state.clear and SQL; admin cancel before status and clearing affected requester, audit and publication.

- [process_resreq_reject_reason](../../../../../handlers_admin.py) (line 6094, finding 2). state.clear before reject SQL. Reuse T050lk-ll-P09. Owner: T053.
- [cb_resreq_admin_cancel](../../../../../handlers_admin.py) (line 6352, finding 2). admin_cancel_reseller_request before requester FSM clear. Reuse T050lk-ll-P09. Owner: T053.

Reason uses stored status, rid, actor and submitted reason; cancel uses selected rid and admin. Verify rejection after clear and cancel before clearing selected requester; mutate recipient or publish the same message before SQL.


### R22 · Open requests keyboard

P14 · selector LM. Senior adm_reseller_requests_menu with mixed open rows. Suppress composite controls before replace_admin_view; retain actual eligible legacy cancel callback ID and count of visible rows, no SQL changes.

- [cb_admin_reseller_requests_menu](../../../../../handlers_admin.py) (line 6335, finding 2). replace_admin_view with reseller_requests_open_kb(requests). Reuse T050lk-ll-P09. Owner: T053.

Authorized mixed list has one actionable resreq_admin_cancel:<legacy rid> per eligible legacy row, no marked ID and explicit composite exclusion. Assert displayed count and callback recipient/admin message; mutate keyboard to use unfiltered IDs while keeping text filtered.


### R23 · Dedicated preparation

P15 · selector LM. Owned awaiting_bot_info; enter continuation, token and owner-id states separately. Before waiting_bot_token, remote identity read, persisted token/owner and prompt to nominated owner.

- [reseller_request_continue](../../../../../handlers_user.py) (line 5264, finding 2). waiting token FSM data/state. Reuse T050li-lj. Owner: T053.
- [reseller_request_bot_token](../../../../../handlers_user.py) (line 5276, finding 2). remote bot identity lookup. Reuse T050li-lj. Owner: T053.
- [reseller_request_owner_id](../../../../../handlers_user.py) (line 5306, finding 2). persist selected bot owner ID. Reuse T050li-lj. Owner: T053.

Continue sets waiting_bot_token before prompt. Token: get_me, close remote, set_reseller_request_bot(rid,TOKEN,USERNAME), FSM data/state, requester prompt. Owner entry persists nominated ID while awaiting_bot_info before self-confirmation or sending external resreq_ownerx_ok/no:<rid> to 6102.


### R24 · Owner decisions

P15 · selector LM. Resume with matching nominated actor. Before requester clear, external markup edit, or owner reset/FSM/notice respectively. Retain actual finalizer arguments.

- [reseller_request_owner_id_confirmed](../../../../../handlers_user.py) (line 5567, finding 2). requester state.clear. Reuse T050li-lj. Owner: T053.
- [reseller_request_owner_confirm_external](../../../../../handlers_user.py) (line 5580, finding 2). external confirmation markup edit. Reuse T050li-lj. Owner: T053.
- [reseller_request_owner_reject_external](../../../../../handlers_user.py) (line 5601, finding 2). reset request owner before FSM/notice. Reuse T050li-lj. Owner: T053.

Self-confirm clears requester before claim. External accept edits nominated owner's markup before claim. Reject resets owner_telegram_id=None, edits owner view, restores requester waiting_owner_id and notifies requester; assert state at dispatch and mutate swapped recipient.


### R25 · User menu and cancellation

P16 · selector LM. Before positive acknowledgment, actionable menu even on direct helper invocation, or owned status=cancelled. Keep permitted awaiting_payment/awaiting_bot_info predicates of each entry.

- [reseller_request_pay](../../../../../handlers_user.py) (line 5007, finding 2). success call.answer before menu. Reuse T050le-lf. Owner: T053.
- [_send_reseller_payment_menu](../../../../../handlers_user.py) (line 4625, finding 2). effective payment-method/tier reads and actionable keyboard. Reuse T050le-lf. Owner: T053.
- [reseller_request_cancel](../../../../../handlers_user.py) (line 5109, finding 2). set_reseller_request_status(request_id,'cancelled'). Reuse T050le-lf. Owner: T053.

Payment callback’s plain answer precedes permitted helper publication. Direct helper publishes effective selected methods/price for rid; cancellation updates just the owned rid then edits/answers. Mutate helper to publish sibling rid or cancel status after success.


### R26 · User payment method and phone

P17 · selector L. Original16 covers own request marker. Select later item before method SQL/invoice, resume with valid phone before custom invoice/clear. Legacy amount 120000 and phone 09123456789 belong to selected requester.

- [reseller_request_choose_payment](../../../../../handlers_user.py) (line 5021, finding 2). set_reseller_request_status(req.id,'awaiting_payment',payment_method=method). Reuse T050jx-jy. Owner: T053.
- [reseller_request_payment_phone](../../../../../handlers_user.py) (line 5085, finding 2). create_invoice_for(...,customer_phone=phone). Reuse T050jx-jy. Owner: T053.

Original16 permitted method dispatch remains keyed to (tenant,BUYER,'reseller_request',rid,120000,label); for phone-enabled custom gateway include customer_phone='09123456789', then clear. Observe status before invoice dispatch and old FSM during invoice creation.


### R27 · Receipt continuation

P17 · selector L. Use eligible live request without conflicting state, accepted media and selected later item. Before receipt file/status and admin forwarding; retain selected file_id/type, awaiting_payment_review and exact payok/payreject controls.

- [reseller_request_receipt_catch](../../../../../handlers_user.py) (line 5127, finding 2). set_reseller_request_receipt(req.id,file_id,receipt_type). Reuse T050jx-jy. Owner: T053.

Use one accepted media transport, persist file ID/type and awaiting_payment_review before forwarding to OWNER with resreq_payok/payreject:<rid>. Mutate status after forward without changing number of calls.


### R28 · Extra reseller settlement

P18 · selector L. Actual kind=reseller_request, first SQL settlement or handoff. Keep selected requester and resreq_continue ID after SQL; unrelated same-number order retained.

- [_finalize_reseller](../../../../../extra_gateway_payment.py) (line 272, finding 2). complete_reseller_request_gateway_payment(request_id). Reuse T050ef-eg. Owner: T052.
- [deliver](../../../../../extra_gateway_payment.py) (line 302, finding 2). _finalize_reseller(db,bot,invoice). Reuse T050ef-eg. Owner: T052.

Typed deliver calls _finalize_reseller(db,bot,invoice). Finalizer settles invoice.ref_id, selects req.user_id and tier, then sends token continuation to that user with resreq_continue:<rid>. Preserve ordinary same-number order and no wallet delta.


### R29 · Web reseller settlement

P18 · selector L. Before conditional SQL, tier access and tenant sendMessage to req.user_id; retain paid/already-settled behavior.

- [_complete_reseller_gateway_payment](../../../../../miniapp/server.py) (line 2987, finding 2). complete_reseller_request_gateway_payment(request_id). Reuse T050id-ie. Owner: T052.

Permit awaiting_payment -> awaiting_bot_info and tenant-token sendMessage to req.user_id with resreq_continue:<rid>. Stub only HTTP; switch recipient to invoice.user_id (seed different), or send before selected SQL.


### R30 · Generic and custom settlement

P19 · selector L. Generic reseller handoff before notification; custom wrapper writes invoice completed before generic handoff on allowed path. Observe each directly with selected request.

- [_complete_generic_gateway_payment](../../../../../miniapp/server.py) (line 3020, finding 2). _complete_reseller_gateway_payment(db,tenant,invoice). Reuse T050if-ig. Owner: T052.
- [_complete_custom_gateway_payment](../../../../../miniapp/server.py) (line 2978, finding 2). update_custom_gateway_invoice_status(invoice.id,'completed'). Reuse T050ih-ii. Owner: T052.

Generic return/handoff uses exact (db,tenant,invoice); custom updates selected custom invoice completed before same handoff, completed duplicate returns early. Capture status at entry and mutate to complete after handoff.


### R31 · Verified reseller callbacks

P20 · selector L. Resolve each provider invoice from payload/query ID then refuse before try_verify_and_finalize, remote verification, SQL/log or settlement. Use accepted tenant and provider lookup, assert persisted status at handoff.

- [api_abangateway_webhook](../../../../../miniapp/server.py) (line 1952, finding 2). Aban try_verify_and_finalize(db,invoice). Reuse T050hv-hw. Owner: T052.
- [api_blupal_webhook](../../../../../miniapp/server.py) (line 2226, finding 2). BluPal try_verify_and_finalize(db,invoice). Reuse T050hx-hy. Owner: T052.

Actual Aban/BluPal look up the incoming external invoice ID; the old reference inserts its guard immediately before reseller completion, after try_verify_and_finalize and log. New trace includes verifier and log from entry. On permit verify selected invoice, log verified_now then settle matching rid and notify req.user_id.


### R32 · Plisio reseller callback

P20 · selector L. Authenticated callback with a matched txn_id. Resolve the affected invoice before the unconditional verified-event log, which currently precedes the lookup. Keep selected gateway status, committed log and reseller handoff, no unrelated mutation.

- [api_plisio_webhook](../../../../../miniapp/server.py) (line 3463, finding 2). log_webhook_event(gateway='plisio',txn_id,status,verified=True). Reuse T050hz-ia. Owner: T052.

Plisio uses verified txn_id, logs verified status before its current lookup, updates crypto status/currency then settles and notifies. Preflight the matched protected row before that log; preserve order and data of permitted log/status/recipient. Mutate log before guard independently of status.


### R33 · Bank retrieval and link lookup

P21 · selector B. Mark owned selected configs row alone before listing ID/link or matching URL fetch. api_sub_info also selects custom service by URL: mark its custom product alone with ordinary/absent parent. No same-number catalog inference.

- [api_orders](../../../../../miniapp/server.py) (line 506, finding 5). signed user upsert then link/ID list. Reuse T050i. Owner: T053.
- [api_sub_info](../../../../../miniapp/server.py) (line 1319, finding 5). signed upsert then fetch_sub_info(link). Reuse T050i. Owner: T053.

Owned approved order list retains exact link/config_ids and sibling visibility. In sub-info match only the requested owned URL (bank attachment or custom service); allowed fetch_sub_info(link) once. Swapping match to another owned service must fail while unrelated marked rows do not block.


### R34 · Custom service reads

P21 · selector C. Owned listing, expiring selection, owned history ID respectively. Before export/history/URL. Include selected orderless custom config, null product legal, unrelated custom/ordinary ID collision.

- [api_custom_configs](../../../../../miniapp/server.py) (line 578, finding 5). signed upsert then owned service payload. Reuse T050i. Owner: T053.
- [api_expiring](../../../../../miniapp/server.py) (line 1356, finding 5). signed upsert then fetch_sub_info for expiring rows. Reuse T050i. Owner: T053.
- [api_custom_config_history](../../../../../miniapp/server.py) (line 756, finding 5). signed upsert then history read/output. Reuse T050i. Owner: T053.

Custom list returns selected subscription_url and service attributes; expiry must resolve the eligible active non-test custom row even though the union projects NULL product_id. History uses owned <id> only. Preserve signed response and fetch trace; guard before issuing any fetch for the returned set.


### R35 · Custom service settings

P22 · selector C. Per actual owned ID before provider toggle/rename or auto_renew SQL. Keep exact username, provider server, new name/state, local history and response.

- [api_custom_config_toggle](../../../../../miniapp/server.py) (line 663, finding 5). signed upsert then provider.set_enabled. Reuse T050j. Owner: T053.
- [api_custom_config_rename](../../../../../miniapp/server.py) (line 682, finding 5). signed upsert then provider.rename_user. Reuse T050j. Owner: T053.
- [api_custom_config_auto_renew](../../../../../miniapp/server.py) (line 713, finding 5). signed upsert then set_custom_config_auto_renew. Reuse T050j. Owner: T053.

Toggle provider.set_enabled(username,new_enabled) then persist owned flag/history. Rename provider.rename_user(old,new_label) then local name/history. Auto-renew set_custom_config_auto_renew(cc.id,tg_id,body.enabled) then auto_renew_toggle history. Change username or reverse history/state order.


### R36 · Custom service removal and cut

P22 · selector C. Before selected remote/local removal or credential/link reset; retain siblings, old owner/history and accepted remote-error behavior within original bounds.

- [api_delete_custom_config](../../../../../miniapp/server.py) (line 604, finding 5). signed upsert then selected deletion. Reuse T050j. Owner: T053.
- [api_custom_config_cut_access](../../../../../miniapp/server.py) (line 770, finding 5). signed upsert then provider.revoke_credentials. Reuse T050j. Owner: T053.

Delete selected owned service through the existing actual handler; cut calls revoke_credentials(username), stores rotated subscription URL on selected cc.id and appends cut_access. Retain original provider/local ordering and sibling URL, reject before remote.


### R37 · Signed custom transfer

P23 · selector C. Before owned recipient transfer/history/notification; use valid different recipient, observe exact selected row only.

- [api_custom_config_transfer](../../../../../miniapp/server.py) (line 725, finding 5). signed upsert then transfer_custom_config(cc.id,tg_id,target_id). Reuse T050j. Owner: T053.

Allow transfer_custom_config(cc.id,tg_id,target_id), transfer history then recipient notification through tenant bot. Freeze IDs at each effect: changing only target to another valid user must fail.


### R38 · Signed renewal selection

P23 · selector C. Before publishing available plans or starting plan checkout. Retain accepted plan/target, actor, price and permitted legacy renewal.

- [api_custom_config_renewal_full_plans](../../../../../miniapp/server.py) (line 815, finding 5). signed upsert then plan price/volume/days list. Reuse T050k. Owner: T053.
- [api_custom_config_renew_full](../../../../../miniapp/server.py) (line 840, finding 5). signed upsert then wallet debit and create_renewal_order. Reuse T050k. Owner: T053.

Plans publish prices and volume/days for active auto-provision products on selected server. Full checkout may debit min(wallet,price) then create_renewal_order(tg_id,'custom',cc.id,'full',add_volume,add_days,price,wallet_used). Mutate target ID and debit before guard.


### R39 · Owner web service decisions

P24 · selector C. Owner users permission, custom product only. Before provider delete or ownership SQL. Preserve original35/36 exact audit, recipient, retained fields/history and scheduled notification.

- [api_admin_custom_config_delete](../../../../../admin_panel/server.py) (line 2791, finding 5). provider deletion before local removal. Reuse T050kr-ks. Owner: T052.
- [api_admin_custom_config_transfer](../../../../../admin_panel/server.py) (line 2731, finding 5). transfer owned record before history/audit and scheduled notification. Reuse T050kr-ks. Owner: T052.

Owner web delete remote then local delete then audit; transfer owned ID, new owner, transfer history, attributed audit then scheduled notification. Preserve original35/36 best-effort remote/error fixture only as a dependency. Swap ordinary versus custom getter at matched numeric ID.


### R40 · Direct custom renewal

P25 · selector T. Ordinary renewal order, owned custom target marker alone then selected custom product alone. Before get_provider/remote update and apply/history. Direct pool accepted T050bh; gateway caller T050bd cannot cover this entry.

- [execute_renewal](../../../../../renewal_engine.py) (line 20, finding 6). get_provider(server), update_user(cc.username, add_volume_gb,add_days,reset_usage,preserve_remaining). Reuse T050a, T050bd-be, T050bh-bi. Owner: T051.

Allowed full custom renewal updates username with reset_usage=True,preserve_remaining=True, reads real returned cap, applies (cc.id,volume,days,full_reset=True,set_volume_gb=cap), adds history. Borrow accepted panel/SQL oracle, directly enter engine. Change provider username or persist before remote success.


### R41 · Manual web review

P26 · selector T. Pending ordinary custom order selects custom_product_id or renewal order selects owned target and its product. Before actual claim or reject/refund. Preserve approved composite manual workflow dispatch.

- [api_approve_order](../../../../../admin_panel/server.py) (line 2241, finding 6). claim_order(order_id). Reuse T050d. Owner: T052.
- [api_reject_order](../../../../../admin_panel/server.py) (line 2358, finding 6). reject_order(order_id) and its refund. Reuse T050d. Owner: T052.

Use order.status=pending and valid review actor. Legacy allow claim_order(id), execute renewal or custom provision, approve, attributed audit and notify(order.user_id). Reject calls reject_order(id) and observes wallet/refund and status before customer notification. Wrong order with equal amount must fail.


### R42 · Manual Telegram rejection

P26 · selector T. Authorized registered reject callback; same typed selectors before reject/refund, buyer notice/admin edit. Reuse cb_order_approve custom/renewal acceptance.

- [cb_order_reject](../../../../../handlers_admin.py) (line 1977, finding 6). reject_order(order_id). Reuse T050d. Owner: T052.

Registered order_reject:<oid> with real pending row. Assert selected rejected status, exact wallet effect, selected buyer notification and admin result in order; preserve other order and wallet. Change only order ID or notify before refund.


### R43 · Extra invoice SQL selection

P27 · selector X. Apply typed request exclusion before ordering/limit and gateway/open filters. Visible legacy candidate fills excluded slot; exact IDs/order.

- [list_extra_invoices](../../../../../database.py) (line 5485, finding 7). list before gateway/limit output. Reuse T050db-dc, T050df-dg. Owner: T052.
- [list_open_extra_invoices](../../../../../database.py) (line 5497, finding 7). open selection before limit, excluding tgstars. Reuse T050ex-ey. Owner: T052.

Use list_extra_invoices(limit,gateway) newest first and list_open_extra_invoices(limit) ascending, only new/pending non-tgstars. With limit 1 put protected row ahead of eligible one; filtering after limit loses eligible result.


### R44 · Extra invoice SQL maintenance

P27 · selector X. Mixed eligible typed rows; only selected legacy row removed/expired. Separate exact-ID DELETE from bulk expiry and terminal purge; preserve colliding wallet ref and unaffected siblings.

- [expire_stale_extra_invoices](../../../../../database.py) (line 5505, finding 7). bulk UPDATE status and timestamp. Reuse T050dl-dm. Owner: T052.
- [purge_old_extra_invoices](../../../../../database.py) (line 5520, finding 7). bulk DELETE by terminal status/age. Reuse T050dl-dm. Owner: T052.
- [cancel_and_delete_extra_invoice](../../../../../database.py) (line 5516, finding 7). DELETE by selected invoice ID. Reuse T050dd-de. Owner: T052.

Use actual extra table SQL; blocked request row remains identical, allowed stale row expires, allowed terminal row is removed at cutoff and selected permitted cancel deletes precisely that ID. Mutate SELECT association to invoice.id in each UPDATE/DELETE.


### R45 · Extra payable selection

P28 · selector X. Selected live fixed request before returning reusable invoice, remote create or positive payable. Retain exact gateway/tenant, amount and reuse/new branch identity.

- [create_invoice_for](../../../../../extra_gateway_payment.py) (line 141, finding 7). reusable payable lookup/result or provider invoice creation. Reuse T050cp-cq. Owner: T052.
- [ref_still_payable](../../../../../extra_gateway_payment.py) (line 359, finding 7). True for payable ref. Reuse T050cr-cs. Owner: T052.

Bind kind/ref_id to selected request, get_pending_extra_invoice_for_ref(gateway,kind,rid); existing result returns without duplicate call; new remote create persists selected gateway/user/amount/ref and URL. Direct payable allows valid unrelated request and pending wallet collision; positive authorization before admission fails.


### R46 · Extra status and processing

P29 · selector X. Before remote status/claim or process handoff. Keep selected invoice argument and verified_now then deliver; preserve release semantics within accepted bounds.

- [check_invoice](../../../../../extra_gateway_payment.py) (line 243, finding 7). _remote_state(db,invoice). Reuse T050ct-cu. Owner: T052.
- [process_invoice](../../../../../extra_gateway_payment.py) (line 332, finding 7). check_invoice(db,invoice). Reuse T050cv-cw. Owner: T052.

check_invoice paid response claims invoice.id before verified_now. process_invoice invokes check then deliver(db,bot,invoice,notifier); observe selected ID and status at handoff. A permissive downstream and a cache hit distinguish caller bypass.


### R47 · Stars settlement

P29 · selector X. Valid owned XTR invoice and matching amount before merge charge_id, claim then deliver. Exact persisted charge at claim; preserve siblings.

- [process_stars_payment](../../../../../extra_gateway_payment.py) (line 371, finding 7). merge_extra_invoice_meta(invoice_id,{'charge_id':charge_id}). Reuse T050cf-cg. Owner: T052.

Valid XTR: merge charge_id, claim same invoice, re-read then typed deliver. Assert selected charge at claim and actual claim before delivery. Change only charge ID, or move merge after claim preserving call count.


### R48 · Stars registered entries

P30 · selector X. Valid xg payload before positive authorization or charge dispatch. Observe through permitted downstream with exact actor, amount, currency, Telegram charge ID, notifier and result recipient.

- [stars_pre_checkout](../../../../../extra_gateway_user.py) (line 69, finding 7). query.answer(ok=True). Reuse T050cj-ck. Owner: T052.
- [stars_successful_payment](../../../../../extra_gateway_user.py) (line 87, finding 7). process_stars_payment with selected owner, XTR amount and charge ID. Reuse T050cj-ck. Owner: T052.

Use xg:<invoice_id>, owned pending tgstars, XTR and exact payable_amount. Precheckout answers ok=True only on allowed ref; composite answer explicitly refuses. Successful input passes invoice ID, payer, amount, currency, telegram_payment_charge_id and notifier to processor before responding to payer.


### R49 · Customer extra status

P30 · selector X. Before positive acknowledgment/remote handoff; permitted status uses selected invoice and correct user message.

- [cb_check_extra_gateway](../../../../../extra_gateway_user.py) (line 101, finding 7). positive callback acknowledgment before process_invoice. Reuse T050ch-ci. Owner: T052.

Owned xgw_check:<iid> publishes progress only on allow, processes exact invoice with notifier and returns result to caller. Mutate progress acknowledgment before guard even if downstream refuses.


### R50 · Extra invoice poll

P31 · selector X. Bound one real tick; mixed selected open rows, permissive downstream; protect bookkeeping/dispatch, process and send only eligible invoice to invoice.user_id. Reuse accepted clock/cache/housekeeping dependence.

- [poll_loop](../../../../../extra_gateway_payment.py) (line 392, finding 7). housekeeping then open selection, cache insert and process_invoice for selected invoice. Reuse T050cx-cy, T050ex-ey. Owner: T052.

One deterministic tick includes real expire/purge(7), list_open(100), per-ID cache, allowed process and send_message(invoice.user_id,text). Record exact eligible ID at cache/processor before send. Wrong recipient or poisoning protected cache entry must be detectable.


### R51 · Extra admin listing

P32 · selector X. Use actual loader and registered listing. Direct SQL handles affected rows; the listing independently admits before invoking housekeeping and publishing the keyboard.

- [_load_invoices](../../../../../extra_gateway_admin.py) (line 89, finding 7). expire then purge(7) then list(50,key). Reuse T050db-dc. Owner: T052.
- [_show_invoices](../../../../../extra_gateway_admin.py) (line 94, finding 7). loader then replace_admin_view with invoice controls. Reuse T050db-dc. Owner: T052.

Use registered adm_xgw_payments:<key>. Existing mixed-list preflight explicitly alerts before housekeeping, renders only allowed controls; typed marked request must preserve that observation, including when it is outside the visible page but in global housekeeping. Direct loader relies on real protected SQL. All-legacy order is expire, purge(7), list(50,key), render.


### R52 · Extra admin decisions

P32 · selector X. Authorized selected invoice; before actionable render, selected delete/refresh or acknowledgment/remote verification respectively. Preserve actual notifier/admin recipient.

- [cb_view_xgw_invoice](../../../../../extra_gateway_admin.py) (line 236, finding 7). replace_admin_view with selected amount/controls. Reuse T050cz-da. Owner: T052.
- [cb_cancel_xgw_invoice](../../../../../extra_gateway_admin.py) (line 296, finding 7). cancel_and_delete_extra_invoice before success acknowledgment. Reuse T050cz-da. Owner: T052.
- [cb_check_xgw_invoice](../../../../../extra_gateway_admin.py) (line 274, finding 7). positive acknowledgment before process_invoice. Reuse T050dv-dw. Owner: T052.

View selected invoice with actionable view/check/cancel controls, cancel selected ID then alert and refresh key, verify acknowledges then calls process_invoice(db,bot,invoice). Keep wallet collision. Mutate selected keyboard ID, actor/result recipient or delete-before-refusal.


### R53 · Signed provider invoice creation

P33 · selector O. One valid joined pending order per independent binding. Preserve selected amount/user/order/tenant/gateway and returned invoice URL, real signed pre-upsert entry. Use one representative missing typed selector per binding plus both resolver mechanisms in packet.

- [api_order_crypto_invoice](../../../../../miniapp/server.py) (line 1848, finding 7). signed upsert then crypto method validation/creation. Bind custom order product. Reuse T050h. Owner: T053.
- [api_order_abangateway_invoice](../../../../../miniapp/server.py) (line 1910, finding 7). signed upsert then Aban creation. Bind custom renewal target. Reuse T050h. Owner: T053.
- [api_order_blupal_invoice](../../../../../miniapp/server.py) (line 2184, finding 7). signed upsert then BluPal creation. Bind pool renewal target product. Reuse T050h. Owner: T053.
- [api_order_noapay_invoice](../../../../../miniapp/server.py) (line 2454, finding 7). signed upsert then Noapay creation. Bind custom renewal target product. Reuse T050h. Owner: T053.

For each actual signed provider route use real joined actor, enabled method, pending owned order. Preserve _require_payment_method_allowed(db,order.final_price,method,order.product_id,order=order) where present and actual create helper with tenant, tg_id, 'order', oid, final_price, label. Capture one permitted dispatch and returned fields per binding.


### R54 · Signed keyed and card creation

P33 · selector O. Before auth write and keyed dispatch or amount reservation. Keep valid enabled method and accepted exact payable/reference. One key per handler.

- [api_order_extra_gateway_invoice](../../../../../miniapp/server.py) (line 2564, finding 7). signed upsert then selected extra gateway dispatch. Bind custom order product. Reuse T050h. Owner: T053.
- [api_order_custom_gateway_invoice](../../../../../miniapp/server.py) (line 3183, finding 7). signed upsert then custom gateway dispatch. Bind custom renewal target. Reuse T050h. Owner: T053.
- [api_order_card_auto_invoice](../../../../../miniapp/server.py) (line 3310, finding 7). signed upsert then card amount reservation. Bind pool renewal target. Reuse T050h. Owner: T053.

Extra uses registry gateway, custom uses gateway_key and card reserves amount for kind='order',ref_id=oid,user=tg_id. Retain native returned invoice details, including card payable amount. Bypass one independently registered operation in signed dependency while retaining resolver for others.


### R55 · Card status maintenance

P34 · selector V. Owned selected invoice before global stale expiry, then re-read same invoice and return status-specific callback to owner. Ordinary stock product alone is missing from the custom-product getter.

- [cb_check_card_auto](../../../../../handlers_user.py) (line 334, finding 7). expire_stale_card_to_card_invoices before status re-read. Reuse T050at. Owner: T053.

Owned card status binds selected invoice ID, runs expiry then re-reads same ID and reports completed/manual_review/pending. Keep valid wallet amount collision and sibling flags; positive status published before expiry re-read fails.


### R56 · Customer provider status

P35 · selector V. Owned invoice, independently bound each. These three issue positive check acknowledgment before verifier. Retain T050au–aw custom-product negatives. Their GUARD restricts blocked_order to is_custom_config and uses get_custom_config_product only. Include ordinary stock product (as well as card-auto) and ordinary stock order alone because the accepted status fixtures create custom orders; downstream paid-order tests cannot observe the earlier acknowledgment.

- [cb_check_abangateway](../../../../../handlers_user.py) (line 923, finding 7). positive callback acknowledgment before Aban verification. Reuse T050au. Owner: T053.
- [cb_check_blupal](../../../../../handlers_user.py) (line 960, finding 7). positive callback acknowledgment before BluPal verification. Reuse T050av. Owner: T053.
- [cb_check_noapay](../../../../../handlers_user.py) (line 997, finding 7). positive callback acknowledgment before Noapay verification. Reuse T050aw. Owner: T053.

Each remote status entry answers progress then verifies its own invoice, selects permitted topup/order result and publishes to caller. Use matching external token/ID and verify ref_id distinct from invoice.id. A marked reseller ref cannot reach ordinary finalize_paid_order through the non-topup branch.


### R57 · Admin Aban and BluPal verify

P36 · selector V. Use prior catalog/custom and pool product controls. Add pool target discriminator itself, owned custom renewal target/product and fixed request before acknowledging or verifying.

- [cb_check_abangateway_invoice](../../../../../handlers_admin.py) (line 2194, finding 7). positive acknowledgment before Aban verifier/status claim. Reuse T050bn-bo, T050br-bs. Owner: T052.
- [cb_check_blupal_invoice](../../../../../handlers_admin.py) (line 2370, finding 7). positive acknowledgment before BluPal verifier/status claim. Reuse T050bp-bq, T050bt-bu. Owner: T052.

Retain accepted Aban/BluPal permitted remote/claim/SQL/result path. Guard before admin progress message even for an otherwise correct negative verifier. Use marked pool config with unmarked product, or owned custom target in different table even if pool has matching ID.


### R58 · Admin Noapay verify

P36 · selector V. P12 order/catalog only. Add custom product, renewal target/product and fixed request before checking acknowledgment; same-number order must never reach finalize_paid_order on refused request.

- [cb_check_noapay_invoice](../../../../../handlers_admin.py) (line 2563, finding 7). positive acknowledgment before Noapay verifier/status claim. Reuse T050lp-lq-P12. Owner: T052.

Keep R04 native paid path and P12 topup wallet +321. Prevent progress alert, verification, completion/write and wrong-order fulfillment on typed request. Mutate only kind dispatch to ordinary order while preserving invoice ID/status.


### R59 · Signed IPN typed selection

P37 · selector V. Independent valid HMAC-SHA512 in selected tenant. Before merging payment_id/payment_status; subsequent remote lookup consumes ID. Retain untouched metadata keys and exact string payment ID.

- [api_nowpayments_ipn](../../../../../miniapp/server.py) (line 2611, finding 7). merge_extra_invoice_meta in selected tenant. Reuse T050lp-lq-P12. Owner: T053.

Use correct tenant, independent signature, matching order_number and gateway. Allowed updates only payment_id/payment_status strings on selected row; 'keep' and price_usd survive. Wrong tenant, merge before refusal or loss of other metadata fails.


### R60 · Signed Noapay notification

P37 · selector V. Use actual selected invoice and valid authentication before verify/log/handoff. Distinguish typed request from same-number order.

- [api_noapay_webhook](../../../../../miniapp/server.py) (line 2636, finding 7). try_verify_and_finalize before verified log/settlement. Reuse T050fv-fw. Owner: T053.

Valid raw signature, invoice token lookup, then verify, log result and re-fetch before generic completion. Assert no logs or remote/status on selected protected ref; keep legacy verified result, txn and recipient. Drop re-fetch or advance log.


### R61 · Matched SMS and signed card status

P38 · selector V. Valid token, units and amount-matched candidate before match/status/log/settlement. Signed owned status before auth write/expiry; retain exact amount/status.

- [api_sms_forwarder_webhook](../../../../../miniapp/server.py) (line 3351, finding 7). match_and_complete before matched-event log. Reuse T050fz-ga. Owner: T053.
- [api_card_auto_invoice_status](../../../../../miniapp/server.py) (line 3340, finding 7). signed upsert then stale expiry. Reuse T050i. Owner: T053.

SMS uses verified token and unit-normalized matched amount, before expiry/match_and_complete, matched log and generic settlement. Bind selected candidate, not invoice of same displayed amount in another tenant. Signed status returns only selected status and amount_toman after expiry/re-read.


### R62 · Custom webhook and return

P39 · selector V. Bind configured gateway and actual invoice in each validation path. Before verification, log/status/redirect or custom completion; legacy return and webhook retain their distinct response and ordering.

- [api_custom_gateway_webhook](../../../../../miniapp/server.py) (line 3224, finding 7). verified webhook log before status/settlement. Reuse T050gb-gc. Owner: T053.
- [api_custom_gateway_return](../../../../../miniapp/server.py) (line 3397, finding 7). compute send amount/remote verify before HTML/result. Reuse T050gd-ge. Owner: T053.

Custom webhook matches configured gateway ID/txn or gateway_ref, logs verified status and hands selected invoice to wrapper. Return resolves gateway+txn, computes send amount, verifies exact amount/order/gateway_ref/query/tenant then status and HTML. Change gateway ID or move log/remote before guard.


### R63 · crypto database maintenance

P40 · selector H. Real crypto table. Expire new/pending with non-null expires_at in the past; purge completed/expired/cancelled/error/mismatch older than seven days by COALESCE(updated_at,created_at); cancel by selected invoice ID. Pair eligible composite and ordinary rows per predicate. Assert exact remaining rows and timestamps.

- [expire_stale_crypto_invoices](../../../../../database.py) (line 5126, finding 8). bulk eligible expiry UPDATE. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [purge_old_crypto_invoices](../../../../../database.py) (line 5143, finding 8). bulk terminal-age DELETE. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cancel_and_delete_crypto_invoice](../../../../../database.py) (line 5138, finding 8). selected invoice ID DELETE. Reuse T050cz-da, T050ex-ey. Owner: T052.

Real crypto table. Expire new/pending with non-null expires_at in the past; purge completed/expired/cancelled/error/mismatch older than seven days by COALESCE(updated_at,created_at); cancel by selected invoice ID. Pair eligible composite and ordinary rows per predicate. Assert exact remaining rows and timestamps. On direct bulk calls retain the exact protected row including updated_at. Mutate only the scope of the WHERE clause, keeping the date/status constraint active.


### R64 · crypto admin operations

P41 · selector H. Registered authorized list invokes expire/purge before display; render eligible legacy controls only. Direct view refuses before publishing selected data/actions. Refuse selected cancellation before SQL or success alert; permitted delete then acknowledge then maintenance/refresh even with unrelated eligible composite. Check order via snapshots at answer/edit and exact invoice IDs.

- [cb_admin_crypto_payments](../../../../../handlers_admin.py) (line 2039, finding 8). global expiry then purge(days=7), list(50) and render. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cb_view_crypto_invoice](../../../../../handlers_admin.py) (line 2056, finding 8). selected payment data and action controls in replace_admin_view. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cb_cancel_crypto_invoice](../../../../../handlers_admin.py) (line 2101, finding 8). cancel_and_delete selected invoice then success acknowledgment and refresh. Reuse T050cz-da, T050ex-ey. Owner: T052.

Registered authorized list invokes expire/purge before display; render eligible legacy controls only. Direct view refuses before publishing selected data/actions. Refuse selected cancellation before SQL or success alert; permitted delete then acknowledge then maintenance/refresh even with unrelated eligible composite. Check order via snapshots at answer/edit and exact invoice IDs. Use list limit 50 and cutoff seven days. For an allowed view, assert selected amount, owner/ref and status-appropriate keyboard IDs before the final call.answer(). Keep the older composite row intact even if the cancelled legacy invoice belongs to another user.


### R65 · abangateway database maintenance

P42 · selector H. Real abangateway table. Expire new/pending with non-null expires_at in the past; purge completed/expired/cancelled/error older than seven days by COALESCE(updated_at,created_at); cancel by selected invoice ID. Pair eligible composite and ordinary rows per predicate. Assert exact remaining rows and timestamps.

- [expire_stale_abangateway_invoices](../../../../../database.py) (line 5205, finding 8). bulk eligible expiry UPDATE. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [purge_old_abangateway_invoices](../../../../../database.py) (line 5220, finding 8). bulk terminal-age DELETE. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cancel_and_delete_abangateway_invoice](../../../../../database.py) (line 5215, finding 8). selected invoice ID DELETE. Reuse T050cz-da, T050ex-ey. Owner: T052.

Real abangateway table. Expire new/pending with non-null expires_at in the past; purge completed/expired/cancelled/error older than seven days by COALESCE(updated_at,created_at); cancel by selected invoice ID. Pair eligible composite and ordinary rows per predicate. Assert exact remaining rows and timestamps. On direct bulk calls retain the exact protected row including updated_at. Mutate only the scope of the WHERE clause, keeping the date/status constraint active.


### R66 · abangateway admin operations

P43 · selector H. Registered authorized list invokes expire/purge before display; render eligible legacy controls only. Direct view refuses before publishing selected data/actions. Refuse selected cancellation before SQL or success alert; permitted delete then acknowledge then maintenance/refresh even with unrelated eligible composite. Check order via snapshots at answer/edit and exact invoice IDs.

- [cb_admin_abangateway_payments](../../../../../handlers_admin.py) (line 2135, finding 8). global expiry then purge(days=7), list(50) and render. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cb_view_abangateway_invoice](../../../../../handlers_admin.py) (line 2152, finding 8). selected payment data and action controls in replace_admin_view. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cb_cancel_abangateway_invoice](../../../../../handlers_admin.py) (line 2223, finding 8). cancel_and_delete selected invoice then success acknowledgment and refresh. Reuse T050cz-da, T050ex-ey. Owner: T052.

Registered authorized list invokes expire/purge before display; render eligible legacy controls only. Direct view refuses before publishing selected data/actions. Refuse selected cancellation before SQL or success alert; permitted delete then acknowledge then maintenance/refresh even with unrelated eligible composite. Check order via snapshots at answer/edit and exact invoice IDs. Use list limit 50 and cutoff seven days. For an allowed view, assert selected amount, owner/ref and status-appropriate keyboard IDs before the final call.answer(). Keep the older composite row intact even if the cancelled legacy invoice belongs to another user.


### R67 · blupal database maintenance

P44 · selector H. Real blupal table. Expire new/pending with created_at older than one hour; purge completed/expired/cancelled/error older than seven days by COALESCE(updated_at,created_at); cancel by selected invoice ID. Pair eligible composite and ordinary rows per predicate. Assert exact remaining rows and timestamps.

- [expire_stale_blupal_invoices](../../../../../database.py) (line 5293, finding 8). bulk eligible expiry UPDATE. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [purge_old_blupal_invoices](../../../../../database.py) (line 5309, finding 8). bulk terminal-age DELETE. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cancel_and_delete_blupal_invoice](../../../../../database.py) (line 5304, finding 8). selected invoice ID DELETE. Reuse T050cz-da, T050ex-ey. Owner: T052.

Real blupal table. Expire new/pending with created_at older than one hour; purge completed/expired/cancelled/error older than seven days by COALESCE(updated_at,created_at); cancel by selected invoice ID. Pair eligible composite and ordinary rows per predicate. Assert exact remaining rows and timestamps. On direct bulk calls retain the exact protected row including updated_at. Mutate only the scope of the WHERE clause, keeping the date/status constraint active.


### R68 · blupal admin operations

P45 · selector H. Registered authorized list invokes expire/purge before display; render eligible legacy controls only. Direct view refuses before publishing selected data/actions. Refuse selected cancellation before SQL or success alert; permitted delete then acknowledge then maintenance/refresh even with unrelated eligible composite. Check order via snapshots at answer/edit and exact invoice IDs.

- [cb_admin_blupal_payments](../../../../../handlers_admin.py) (line 2312, finding 8). global expiry then purge(days=7), list(50) and render. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cb_view_blupal_invoice](../../../../../handlers_admin.py) (line 2329, finding 8). selected payment data and action controls in replace_admin_view. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cb_cancel_blupal_invoice](../../../../../handlers_admin.py) (line 2399, finding 8). cancel_and_delete selected invoice then success acknowledgment and refresh. Reuse T050cz-da, T050ex-ey. Owner: T052.

Registered authorized list invokes expire/purge before display; render eligible legacy controls only. Direct view refuses before publishing selected data/actions. Refuse selected cancellation before SQL or success alert; permitted delete then acknowledge then maintenance/refresh even with unrelated eligible composite. Check order via snapshots at answer/edit and exact invoice IDs. Use list limit 50 and cutoff seven days. For an allowed view, assert selected amount, owner/ref and status-appropriate keyboard IDs before the final call.answer(). Keep the older composite row intact even if the cancelled legacy invoice belongs to another user.


### R69 · noapay database maintenance

P46 · selector H. Real noapay table. Expire new/pending/opened with created_at older than 65 minutes; purge completed/expired/rejected older than seven days by COALESCE(updated_at,created_at); cancel by selected invoice ID. Pair eligible composite and ordinary rows per predicate. Assert exact remaining rows and timestamps.

- [expire_stale_noapay_invoices](../../../../../database.py) (line 5371, finding 8). bulk eligible expiry UPDATE. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [purge_old_noapay_invoices](../../../../../database.py) (line 5387, finding 8). bulk terminal-age DELETE. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cancel_and_delete_noapay_invoice](../../../../../database.py) (line 5382, finding 8). selected invoice ID DELETE. Reuse T050cz-da, T050ex-ey. Owner: T052.

Real noapay table. Expire new/pending/opened with created_at older than 65 minutes; purge completed/expired/rejected older than seven days by COALESCE(updated_at,created_at); cancel by selected invoice ID. Pair eligible composite and ordinary rows per predicate. Assert exact remaining rows and timestamps. On direct bulk calls retain the exact protected row including updated_at. Mutate only the scope of the WHERE clause, keeping the date/status constraint active.


### R70 · noapay admin operations

P47 · selector H. Registered authorized list invokes expire/purge before display; render eligible legacy controls only. Direct view refuses before publishing selected data/actions. Refuse selected cancellation before SQL or success alert; permitted delete then acknowledge then maintenance/refresh even with unrelated eligible composite. Check order via snapshots at answer/edit and exact invoice IDs.

- [cb_admin_noapay_payments](../../../../../handlers_admin.py) (line 2503, finding 8). global expiry then purge(days=7), list(50) and render. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cb_view_noapay_invoice](../../../../../handlers_admin.py) (line 2520, finding 8). selected payment data and action controls in replace_admin_view. Reuse T050cz-da, T050ex-ey. Owner: T052.
- [cb_cancel_noapay_invoice](../../../../../handlers_admin.py) (line 2592, finding 8). cancel_and_delete selected invoice then success acknowledgment and refresh. Reuse T050cz-da, T050ex-ey. Owner: T052.

Registered authorized list invokes expire/purge before display; render eligible legacy controls only. Direct view refuses before publishing selected data/actions. Refuse selected cancellation before SQL or success alert; permitted delete then acknowledge then maintenance/refresh even with unrelated eligible composite. Check order via snapshots at answer/edit and exact invoice IDs. Use list limit 50 and cutoff seven days. For an allowed view, assert selected amount, owner/ref and status-appropriate keyboard IDs before the final call.answer(). Keep the older composite row intact even if the cancelled legacy invoice belongs to another user.


## Separate dispositions and reused entries

- Finding 2, **_provision_reseller_tier** (covered producer). P01 emits compact JSON with separators comma/colon; use emitted bytes at the stored consumer, including pending_review between separate commits.
- Finding 3, **get_verified_user** (shared dependency). Validate initData with tenant.bot_token; use verified owner before any preflight; callers own four separate signed bindings.
- Finding 5, **Database.add_custom_config** (covered schema association). product_id is optional and names custom_config_products. A missing parent order is legal.
- Finding 6, **handlers_admin.cb_order_approve** (already covered). T050bz-ca custom purchase, bx-by pool renewal and cb-cc custom renewal. Reuse these actual registered branch tests.
- Finding 7, **handlers_user.reseller_request_choose_payment** (covered producer). Original16 passes kind=reseller_request with req.id to real dispatch seams. Its own nonprimary observation is assigned under finding 2.
- Finding 7, **extra_gateway_admin.cb_xgw_payments** (justified alias). No selected invoice effect before _show_invoices. Use this registration to reach the new listing fixture.
- Finding 7, **extra_gateway_admin.cb_xgw_open** (out of scope). Shows gateway settings, selects no invoice.
- Finding 7, **extra_gateway_payment.deliver / _finalize_reseller** (covered dependency). T050ef-eg covers request/primary product. Later list item belongs to finding 2; do not duplicate it under typed invoice entry.
- Finding 8, **Database.get_{crypto,abangateway,blupal,noapay}_invoices** (read dependencies). Each queries its table ORDER BY id DESC LIMIT. Exercise the actual getter and its resulting keyboard through the four list entries. No independent destructive effect in these reads.
- Finding 8, **general web/admin inventory pages and general cleanup** (later task). Retain broader-web release and T192 dispositions for passive unconnected displays, tier wipe, infrastructure destruction, retained files and recovery.
- Finding 9, **Database._connect / get_product / get_products / get_order** (covered interface). Actual cursor result is the test input. No getter changes required.

- Finding 2, **legacy compact-list allocation** (already characterized / owner-approved). WEB and DEDICATED allocate/log the primary only and can complete/notify. Neither safe fulfillment nor parser repair follows.
- Finding 2, **other marker positions, separators and transport faults** (optional characterization). No further cases without a distinct parser, selector or earlier effect.
- Finding 6, **authorized composite manual payment and receipt association** (later task). FR-014 and T211–T214 retain positive beneficiary/order/amount/method/tenant and once-only settlement. The T050 case isolates the legacy claim/refund.
- Finding 7, **live provider settlement and release** (later task). Payment/G-P, broader web and release evidence retain their gates. Offline callers establish isolation only.

## Corrections to existing assertions

Finding 3. `test_composite_miniapp_customer_gets.py:test_customer_get:75–78`, `test_composite_miniapp_bank_delete.py:test_bank_delete:41,44`. Old assumption: one auth upsert even on composite refusal; negative uses post-auth SQL baseline. valid signature, owner and selected record; zero upserts and before-request SQL/sequence identical on refusal. Keep single real upsert, arguments and exact business results on permitted path. Route binding and mixed category/inventory effect traces remain independent assertions. P10 CATG/QUOTEG/OVERG and P11 PRE/G currently run in endpoint bodies. Introduce validated route-specific preflight as in T050h/i/j/k. Observe real auth and business calls; move preflight past upsert to distinguish same response.

Finding 9. `test_composite_telegram_termination.py:test_termination via test_composite_no_bot_fulfillment.py:project`, `test_composite_miniapp_customer_gets.py:project`, `test_composite_miniapp_bank_delete.py:test_bank_delete.convert`, `test_composite_invoice_entry_effects.py:seed.convert / test_signed_nowpayments_ipn tenant wrappers`. Old assumption: unmarked products/orders projected as dict; .get works only on the projection. bypass projection for one genuine sqlite3.Row positive at each of ten entries. Retain marked negative projections, real SQL and permitted effects. Test repaired references and relevant mutants. P09 COND; P10 CATG, QUOTEG, OVERG; P11 and P12 COND. Use optional row plus keys membership and indexed access. Correct matching scratch mutants, never treat a Row exception as a behavioral kill.

## Packet and batch membership

Budget 47 accepted packet suites in 24 batches after the post-B06 audit. Three conditional splits (P15, P33, P35) give an upper planning estimate of 50 suites in 25 batches. Budget final closure reconciliation and final verification separately. Each populated packet cell is one complete offline suite. A singleton occupies its full packet.

|Batch|First packet|Second packet|
|---|---|---|
|B01|P01 R01|P02 R02, R03|
|B02|P03 R04, R05|P04 R06, R07|
|B03|P05 R08|P06 R09|
|B04|P07 R10|P08 R11, R12|
|B05|P09 R13|P10 R14, R15|
|B06|P11 R16, R17|P12 R18, R19|
|B07|P13 R20, R21|P14 R22|
|B08|P15 R23, R24|P16 R25|
|B09|P17 R26, R27|P18 R28, R29|
|B10|P19 R30|P20 R31, R32|
|B11|P21 R33, R34|P22 R35, R36|
|B12|P23 R37, R38|P24 R39|
|B13|P25 R40|P26 R41, R42|
|B14|P27 R43, R44|P28 R45|
|B15|P29 R46, R47|P30 R48, R49|
|B16|P31 R50|P32 R51, R52|
|B17|P33 R53, R54|P34 R55|
|B18|P35 R56|P36 R57, R58|
|B19|P37 R59, R60|P38 R61|
|B20|P39 R62|P40 R63|
|B21|P41 R64|P42 R65|
|B22|P43 R66|P44 R67|
|B23|P45 R68|P46 R69|
|B24|P47 R70||

## Evidence index

Each row identifies the historical oracle used for permitted arguments, persistence and publication. Its negative selector and entry limits are specified above. Review a terminal branch only where the family owns that transition.

|Packet|Actual assertions|Executable reference|Recorded observations|
|---|---|---|---|
|T050lk-ll-P09|[test_composite_telegram_termination.py](../../../../../tests/integration/test_composite_telegram_termination.py)|[variants.py](../T050lk-ll-P09/variants.py)|[evidence.json](../T050lk-ll-P09/evidence.json)|
|T050lm-ln-P10|[test_composite_miniapp_customer_gets.py](../../../../../tests/integration/test_composite_miniapp_customer_gets.py)|[variants.py](../T050lm-ln-P10/variants.py)|[evidence.json](../T050lm-ln-P10/evidence.json)|
|T050lo-P11|[test_composite_miniapp_bank_delete.py](../../../../../tests/integration/test_composite_miniapp_bank_delete.py)|[variants.py](../T050lo-P11/variants.py)|[evidence.json](../T050lo-P11/evidence.json)|
|T050lp-lq-P12|[test_composite_invoice_entry_effects.py](../../../../../tests/integration/test_composite_invoice_entry_effects.py)|[variants.py](../T050lp-lq-P12/variants.py)|[evidence.json](../T050lp-lq-P12/evidence.json)|
|T050kw-kx|[test_composite_admin_initial_supply.py](../../../../../tests/integration/test_composite_admin_initial_supply.py) · [test_composite_no_bot_fulfillment.py](../../../../../tests/integration/test_composite_no_bot_fulfillment.py)|[variants.py](../T050kw-kx/variants.py)|[evidence.json](../T050kw-kx/evidence.json)|
|T050ej-ek|[test_composite_reseller_direct_manual.py](../../../../../tests/integration/test_composite_reseller_direct_manual.py)|[variants.py](../T050ej-ek/variants.py)|[evidence.json](../T050ej-ek/evidence.json)|
|T050eh-ei|[test_composite_reseller_direct_gateway.py](../../../../../tests/integration/test_composite_reseller_direct_gateway.py)|[variants.py](../T050eh-ei/variants.py)|[evidence.json](../T050eh-ei/evidence.json)|
|T050ku-kv|[test_composite_no_bot_fulfillment.py](../../../../../tests/integration/test_composite_no_bot_fulfillment.py)|[variants.py](../T050ku-kv/variants.py)|[evidence.json](../T050ku-kv/evidence.json)|
|T050lg-lh-P08|[test_composite_dedicated_fulfillment.py](../../../../../tests/integration/test_composite_dedicated_fulfillment.py)|[variants.py](../T050lg-lh-P08/variants.py)|[evidence.json](../T050lg-lh-P08/evidence.json)|
|T050ky-kz|[test_composite_payment_approval_callers.py](../../../../../tests/integration/test_composite_payment_approval_callers.py) · [test_composite_no_bot_fulfillment.py](../../../../../tests/integration/test_composite_no_bot_fulfillment.py)|[variants.py](../T050ky-kz/variants.py)|[evidence.json](../T050ky-kz/evidence.json)|
|T050la-lb|[test_composite_web_request_decisions.py](../../../../../tests/integration/test_composite_web_request_decisions.py)|[variants.py](../T050la-lb/variants.py)|[evidence.json](../T050la-lb/evidence.json)|
|T050lc-ld|[test_composite_telegram_review_quote.py](../../../../../tests/integration/test_composite_telegram_review_quote.py)|[variants.py](../T050lc-ld/variants.py)|[evidence.json](../T050lc-ld/evidence.json)|
|T050li-lj|[test_composite_dedicated_preparation.py](../../../../../tests/integration/test_composite_dedicated_preparation.py)|[variants.py](../T050li-lj/variants.py)|[evidence.json](../T050li-lj/evidence.json)|
|T050le-lf|[test_composite_user_request_menu_cancel.py](../../../../../tests/integration/test_composite_user_request_menu_cancel.py)|[variants.py](../T050le-lf/variants.py)|[evidence.json](../T050le-lf/evidence.json)|
|T050jx-jy|[test_composite_reseller_request_callers.py](../../../../../tests/integration/test_composite_reseller_request_callers.py)|[variants.py](../T050jx-jy/variants.py)|[evidence.json](../T050jx-jy/evidence.json)|
|T050ef-eg|[test_composite_extra_reseller_settlement.py](../../../../../tests/integration/test_composite_extra_reseller_settlement.py)|[variants.py](../T050ef-eg/variants.py)|[evidence.json](../T050ef-eg/evidence.json)|
|T050id-ie|[test_composite_direct_reseller.py](../../../../../tests/integration/test_composite_direct_reseller.py)|[variants.py](../T050id-ie/variants.py)|[evidence.json](../T050id-ie/evidence.json)|
|T050if-ig|[test_composite_generic_reseller.py](../../../../../tests/integration/test_composite_generic_reseller.py)|[variants.py](../T050if-ig/variants.py)|[evidence.json](../T050if-ig/evidence.json)|
|T050ih-ii|[test_composite_custom_reseller.py](../../../../../tests/integration/test_composite_custom_reseller.py)|[variants.py](../T050ih-ii/variants.py)|[evidence.json](../T050ih-ii/evidence.json)|
|T050hv-hw|[test_composite_miniapp_aban_reseller.py](../../../../../tests/integration/test_composite_miniapp_aban_reseller.py)|[variants.py](../T050hv-hw/variants.py)|[evidence.json](../T050hv-hw/evidence.json)|
|T050hx-hy|[test_composite_miniapp_blupal_reseller.py](../../../../../tests/integration/test_composite_miniapp_blupal_reseller.py)|[variants.py](../T050hx-hy/variants.py)|[evidence.json](../T050hx-hy/evidence.json)|
|T050hz-ia|[test_composite_miniapp_plisio_reseller.py](../../../../../tests/integration/test_composite_miniapp_plisio_reseller.py)|[variants.py](../T050hz-ia/variants.py)|[evidence.json](../T050hz-ia/evidence.json)|
|T050i|[test_composite_miniapp_retrieval_guards.py](../../../../../tests/integration/test_composite_miniapp_retrieval_guards.py)|[verify.py](../T050i/verify.py)|[evidence.md](../T050i/evidence.md)|
|T050j|[test_composite_miniapp_mutation_guards.py](../../../../../tests/integration/test_composite_miniapp_mutation_guards.py)|[verify.py](../T050j/verify.py)|[evidence.md](../T050j/evidence.md)|
|T050k|[test_composite_miniapp_renewal_guards.py](../../../../../tests/integration/test_composite_miniapp_renewal_guards.py)|[verify.py](../T050k/verify.py)|[evidence.md](../T050k/evidence.md)|
|T050kr-ks|[test_composite_admin_custom_mutations.py](../../../../../tests/integration/test_composite_admin_custom_mutations.py)|[variants.py](../T050kr-ks/variants.py)|[evidence.json](../T050kr-ks/evidence.json)|
|T050a|[test_composite_legacy_guards.py](../../../../../tests/integration/test_composite_legacy_guards.py)|[verify.py](../T050a/verify.py)|[evidence.md](../T050a/evidence.md)|
|T050bd-be|[test_composite_gateway_renewal_guards.py](../../../../../tests/integration/test_composite_gateway_renewal_guards.py)|[variants.py](../T050bd-be/variants.py)|[evidence.json](../T050bd-be/evidence.json)|
|T050bh-bi|[test_composite_gateway_pool_renewal_guards.py](../../../../../tests/integration/test_composite_gateway_pool_renewal_guards.py)|[variants.py](../T050bh-bi/variants.py)|[evidence.json](../T050bh-bi/evidence.json)|
|T050d|[test_composite_order_review_guards.py](../../../../../tests/integration/test_composite_order_review_guards.py)|[verify.py](../T050d/verify.py)|[evidence.md](../T050d/evidence.md)|
|T050db-dc|[test_composite_extra_admin_list_guards.py](../../../../../tests/integration/test_composite_extra_admin_list_guards.py)|[variants.py](../T050db-dc/variants.py)|[evidence.json](../T050db-dc/evidence.json)|
|T050df-dg|[test_composite_extra_list_alias_page_guards.py](../../../../../tests/integration/test_composite_extra_list_alias_page_guards.py)|[variants.py](../T050df-dg/variants.py)|[evidence.json](../T050df-dg/evidence.json)|
|T050ex-ey|[test_composite_extra_open_admission.py](../../../../../tests/integration/test_composite_extra_open_admission.py)|[variants.py](../T050ex-ey/variants.py)|[evidence.json](../T050ex-ey/evidence.json)|
|T050dl-dm|[test_composite_extra_housekeeping_alias_poll_failure_guards.py](../../../../../tests/integration/test_composite_extra_housekeeping_alias_poll_failure_guards.py)|[variants.py](../T050dl-dm/variants.py)|[evidence.json](../T050dl-dm/evidence.json)|
|T050dd-de|[test_composite_extra_cancel_alias_guards.py](../../../../../tests/integration/test_composite_extra_cancel_alias_guards.py)|[variants.py](../T050dd-de/variants.py)|[evidence.json](../T050dd-de/evidence.json)|
|T050cp-cq|[test_composite_extra_direct_create_guards.py](../../../../../tests/integration/test_composite_extra_direct_create_guards.py)|[variants.py](../T050cp-cq/variants.py)|[evidence.json](../T050cp-cq/evidence.json)|
|T050cr-cs|[test_composite_extra_direct_payable_guards.py](../../../../../tests/integration/test_composite_extra_direct_payable_guards.py)|[variants.py](../T050cr-cs/variants.py)|[evidence.json](../T050cr-cs/evidence.json)|
|T050ct-cu|[test_composite_extra_direct_check_guards.py](../../../../../tests/integration/test_composite_extra_direct_check_guards.py)|[variants.py](../T050ct-cu/variants.py)|[evidence.json](../T050ct-cu/evidence.json)|
|T050cv-cw|[test_composite_extra_direct_callers_guards.py](../../../../../tests/integration/test_composite_extra_direct_callers_guards.py)|[variants.py](../T050cv-cw/variants.py)|[evidence.json](../T050cv-cw/evidence.json)|
|T050cf-cg|[test_composite_extra_stars_guards.py](../../../../../tests/integration/test_composite_extra_stars_guards.py)|[variants.py](../T050cf-cg/variants.py)|[evidence.json](../T050cf-cg/evidence.json)|
|T050cj-ck|[test_composite_stars_adapter_guards.py](../../../../../tests/integration/test_composite_stars_adapter_guards.py)|[variants.py](../T050cj-ck/variants.py)|[evidence.json](../T050cj-ck/evidence.json)|
|T050ch-ci|[test_composite_extra_user_guards.py](../../../../../tests/integration/test_composite_extra_user_guards.py)|[variants.py](../T050ch-ci/variants.py)|[evidence.json](../T050ch-ci/evidence.json)|
|T050cx-cy|[test_composite_extra_poll_guards.py](../../../../../tests/integration/test_composite_extra_poll_guards.py)|[variants.py](../T050cx-cy/variants.py)|[evidence.json](../T050cx-cy/evidence.json)|
|T050cz-da|[test_composite_extra_admin_view_cancel_guards.py](../../../../../tests/integration/test_composite_extra_admin_view_cancel_guards.py)|[variants.py](../T050cz-da/variants.py)|[evidence.json](../T050cz-da/evidence.json)|
|T050dv-dw|[test_composite_extra_admin_check_alias_guards.py](../../../../../tests/integration/test_composite_extra_admin_check_alias_guards.py)|[variants.py](../T050dv-dw/variants.py)|[evidence.json](../T050dv-dw/evidence.json)|
|T050h|[test_composite_miniapp_purchase_invoice_guards.py](../../../../../tests/integration/test_composite_miniapp_purchase_invoice_guards.py)|[verify.py](../T050h/verify.py)|[evidence.md](../T050h/evidence.md)|
|T050at|[test_composite_telegram_card_status_guards.py](../../../../../tests/integration/test_composite_telegram_card_status_guards.py)|[variants.py](../T050at/variants.py)|[evidence.md](../T050at/evidence.md)|
|T050au|[test_composite_telegram_abangateway_status_guards.py](../../../../../tests/integration/test_composite_telegram_abangateway_status_guards.py)|[variants.py](../T050au/variants.py)|[evidence.md](../T050au/evidence.md)|
|T050av|[test_composite_telegram_blupal_status_guards.py](../../../../../tests/integration/test_composite_telegram_blupal_status_guards.py)|[variants.py](../T050av/variants.py)|[evidence.md](../T050av/evidence.md)|
|T050aw|[test_composite_telegram_noapay_status_guards.py](../../../../../tests/integration/test_composite_telegram_noapay_status_guards.py)|[variants.py](../T050aw/variants.py)|[evidence.md](../T050aw/evidence.md)|
|T050bn-bo|[test_composite_admin_abangateway_status_guards.py](../../../../../tests/integration/test_composite_admin_abangateway_status_guards.py)|[variants.py](../T050bn-bo/variants.py)|[evidence.json](../T050bn-bo/evidence.json)|
|T050br-bs|[test_composite_admin_aban_catalog_status_guards.py](../../../../../tests/integration/test_composite_admin_aban_catalog_status_guards.py)|[variants.py](../T050br-bs/variants.py)|[evidence.json](../T050br-bs/evidence.json)|
|T050bp-bq|[test_composite_admin_blupal_status_guards.py](../../../../../tests/integration/test_composite_admin_blupal_status_guards.py) · [test_composite_admin_abangateway_status_guards.py](../../../../../tests/integration/test_composite_admin_abangateway_status_guards.py)|[variants.py](../T050bp-bq/variants.py)|[evidence.json](../T050bp-bq/evidence.json)|
|T050bt-bu|[test_composite_admin_blupal_catalog_status_guards.py](../../../../../tests/integration/test_composite_admin_blupal_catalog_status_guards.py)|[variants.py](../T050bt-bu/variants.py)|[evidence.json](../T050bt-bu/evidence.json)|
|T050fv-fw|[test_composite_noapay_webhook_upstream.py](../../../../../tests/integration/test_composite_noapay_webhook_upstream.py)|[variants.py](../T050fv-fw/variants.py)|[evidence.json](../T050fv-fw/evidence.json)|
|T050fz-ga|[test_composite_sms_webhook_upstream.py](../../../../../tests/integration/test_composite_sms_webhook_upstream.py)|[variants.py](../T050fz-ga/variants.py)|[evidence.json](../T050fz-ga/evidence.json)|
|T050gb-gc|[test_composite_custom_webhook_upstream.py](../../../../../tests/integration/test_composite_custom_webhook_upstream.py)|[variants.py](../T050gb-gc/variants.py)|[evidence.json](../T050gb-gc/evidence.json)|
|T050gd-ge|[test_composite_custom_return_upstream.py](../../../../../tests/integration/test_composite_custom_return_upstream.py)|[variants.py](../T050gd-ge/variants.py)|[evidence.json](../T050gd-ge/evidence.json)|

Both approved WEB and DEDICATED compact-list characterizations stand. Legacy fulfillment can allocate and log only the primary, omit the second and still complete or notify. Refuse composites in any position before claim, registration/files/settings, grant/log, completion or publication. Preserve ordinary composite manual payment/full renewal, unrelated wallet topups, invite-only rewards/relationships and nonfixed/freeform requests. Durability, authority and release readiness remain open.
