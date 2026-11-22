# Brief T050le-lf — B03 P06 user payment menu and cancellation

- **Status**: accepted
- **Task/type**: T050 corrective-plan B03/overall72, P06 C13+C14, test-only.
- **Orchestrator**: actual codex/gpt-6.1-sol/high, confirmed inherited/returned supported settings and ROOT binding. executedModel=null, not fabricated. Recommended Sol/high: bounded registered user callbacks and existing SQL fixtures.
- **Coder**: none; owner writes all sensitive money/authority/SQL tests, reference/mutations and acceptance; no nonsensitive remainder.

## Goal and rules

Independently enter owned-awaiting_payment resreq_pay:<id>, actual stored _send_reseller_payment_menu, and owned resreq_cancel:<id> in awaiting_payment/awaiting_bot_info. Preserve ordinary nonfixed volume/commission requests and sibling SQL, no refunds or new cancellation semantics.

“Server-side checks MUST reject unsupported Mini App/reseller-store/supply/direct endpoint paths and unauthorized staff/customer actions, rather than merely hide controls.” [spec FR005]

“Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic.” [spec FR081]

“Existing legacy surfaces remain compatible.” [spec NG01]

Full committed corrective-plan.md uniform contract and C13/C14 control admission/effects: selected composite refuses explicitly before wrapper success answer, menu effective-method/tier reads or actionable respay menu, and cancellation status/edit/answer. Explicit legacy, missing discriminator, unrelated composite and permitted nonfixed requests retain exact selected tier/price/method choices and exact selected cancellation status then message/success answer. Only actual source-supported single selectors here; no invented list-decoder branch or global-composite ban.

## Files and interfaces

Create tests/integration/test_composite_user_request_menu_cancel.py and review/T050le-lf/{variants.py,verify.py,quiet_t3.sh,evidence.json,expected_failures.json,campaign-review.json,full.py,full-config.json,full-inputs.json,offline-review.json,offline-failures.json,review_full.py,full-run-review.json} and B03 acceptance/accounting/settlement artifacts. Update this brief and only T050 accepted subentry at acceptance. Production/spec/contracts/skills/other tests remain read-only.

Actual source: handlers_user.py _reseller_payment_methods:4617, _send_reseller_payment_menu:4625, reseller_request_pay:5007, reseller_request_cancel:5109 and real _safe_edit:169; actual registered user router plus closure helper, actual Database get_effective_reseller_payment_methods/get_reseller_tier/set_reseller_request_status and SQL. keyboards.py reseller_payment_choice_kb:714 exact catalog label/respay and cancellation control. External Telegram transport and selected service_kind projection only; SQL remains actual synthetic Database. No live calls/secrets.

## Tests and how to check

Owner-written20primary cases: pay/menu each explicit legacy/missing/unrelated/nonfixedvolume/composite(10); cancel both admitted statuses × legacy/missing/unrelated/composite plus one volume and one commission control(10). Valid active nonwallet catalog method,12000 price, enabled gold fixed tier, selected auto product, owned request and sibling; commission control uses actual bronze commission tier, volume has no fixed selector. Synthetic transport records SQL and read sequence at each actual action. No arbitrary Cartesian product.

Menu requires exact stored selected-request effective-method read, selected tier read, exact HTML tier/price12000 text and recipient, allowed respay:<method> and resreq_cancel_payment controls; wrapper answers before reads/menu. Cancel requires exact request id/cancelled call, selected row changed only status/updated_at, siblings/FSM/audit/credit/history retained, committed cancellation before exact edited message and success answer. Composite observes zero effects/reads, unchanged SQL and explicit reason without actionable publication. Timestamp is database-owned existing updated_at, not a new clock contract.

Production baseline must pass16 and fail exactly4 intended T053 admission cases, exact IDs/reasons saved. Every case must pass minimal executable reference. Independent pay/menu/cancel omit/late/reason/strictlegacy/missing/unrelated/nonfixed mutations; exact menu price/tier/method/publication, cancellation target/status/message and read/answer/status-before-edit ordering mutations. Helper downstream guard cannot mask upstream success answer: refusal inspects the whole transport trace. Independent admissions not aliased. Recipient fixed by actual input transport; no invented recipient-routing semantics.

Run project .venv/bin/python review/T050le-lf/verify.py then full.py, both via installed verification_runner start --timeout1800 --kill-grace15, own literal worker thread mcp:launch:7621e5d0d10daf43c63a1bfe7f416a7455a94f1564d4ca940c36a9cf366cd109, reviewed quiet wrapper exec /home/nojan/.local/bin/t3 --log-level none with preserved args. Source-only scratch, real synthetic databases, networkdeny and explicit actual scratch/pytest-state. Exact commands/source/tool/dependency/interpreter/generatedvariant identities in records.

Open points: None. Out of scope: fifth family/B04/B05 launches, T050 closure audit, T051–T053 production, refunds, parser repair, ordinary composite payments/full renewal/topups/invite relationships, T192/T211–T214/live/release/G-P acceptance. Preserve all17original excluded untracked bytes and every unpublished commit. Main T050 stays unchecked.

## Reviewer verification

Baseline P05 bda092be5cb8d6f08e0503c6e96a2e06ed957f7f, complete20345unique IDs/15584pass+4761exactdeclared;588characterization+53factorypasses. Old failures outside packet are exact inherited ledger review/T050lc-ld/offline-failures.json. Source/evidence reconciliation: actual handlers/keyboards/SQL, committed corrective-plan.md/json C13/C14 uniform criteria, complete-matrix relevant rows, remaining-gaps GAP09/10, record-review.md and accepted T050jx/jy bounded downstream payment evidence; old choose-payment tests do not enter these upstream callers. Reference inserts only selected fixed/composite guards into real source bodies, same external doubles/SQL, no canned caller or helper. Three actual primary source boundaries; 20new primary cases, zero dependency case recounts.

Mapping: pay/menu/cancel omit/late/reason/strict_* → explicit refusal/unchanged state/read/transport and permitted exact outcomes; menu_price/tier/methods/no_publication/read_order → selected exact output/read assertions; pay_answer_order → answer-before-read trace; cancel_target/status/message/order → exact selected status/retained sibling/committed-at-edit/transport assertions. Automated preflight parses all32distinct variants; no execution counts from preflight. Full offline required after targeted acceptance. No error/setup/type/timeout/noop or survivor is a valid kill.

Verification: pending. No child/delegate/pending request. This packet and B03 remain incomplete until all checks reviewed/acknowledged, acceptance/accounting committed and final settled report delivered to supervisor only.

Reviewed targeted run7e74c61ef67b481ca02c7fa61527d258:129.137s, source_changed=false;20referencepasses,16productionpasses+4exact declaredT053,31valid assertionkills. Independently reconstructed variant/source/input hashes, exact selected caller failing IDs (including direct stored menu) and assertion messages in campaign-review.json. Mutant keyword collection includes some extra cases due module/test names; no additional primary/reference counts. No invalid/survivor/timeout; no dependency cases counted. Runner acknowledged; full offline pending.

Complete offline runbb6b1981ba3841a0b3c07e4b1e8dd335 pending; /home/nojan/.local/state/shopvpn-verification/bb6b1981ba3841a0b3c07e4b1e8dd335/{manifest.json,result.json,check.log}, exact command/routing/1800deadline/15grace/input fingerprints pinned. Only check pending; no acceptance until independent exact collection/failure-reason and identity review.

Acceptance: complete offline bb6b1981ba3841a0b3c07e4b1e8dd335 passed1060.52s source_changed=false,20365unique IDs/hashf873812cc76f7801efadf45f156fbaf567b309edc1e870b843f4887e32ca4b66,15600passes+4765exact declared(4761inherited+4newT053),588characterization+53factorypasses;0errors/skips/reason mismatches, no race/waiver. Independent saved XML/full collection/disjoint partitions/exact failure IDs/canonical reasons/source and diagnostic hash review in full-run-review.json. All six B03runner records reviewed/acknowledged; two whole excluded campaigns counted zero. Original17excluded untracked hash/status checks passed. All new lines reviewed; no prior test/production/spec/contract/skill changed. No unresolved survivor/split/partial, no delegation/request/background responsibility. Tested bytes unchanged by acceptance/accounting edits, no unnecessary rerun. B03 acceptance and finite accounting bound to this containing commit; STOP.
