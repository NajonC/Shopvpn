# T050jz/ka — BATCH65 original Astra #17/#18
Status: accepted
Tests written by: orchestrator, sensitive access/disclosure/authority; coder none, no genuine nonsensitive remainder.
Actual/recommended/session-requested: codex/gpt-6.1-sol/high; capabilities inherited and supported settings confirmed, own thread read confirms exact model/provider. No substitution.

## Goal and scope
Test-only: FR-081 says composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic. T050 requires explicit rejection before effects and preserved legacy characterization; SC-012 requires safe coexistence. T051–T053 implementation remains prohibited. No positive composite UI is built here.
Original #17 list/detail/refresh and #18 inquiry/links/QR/history remain two normal units, combined through shared actual SQL/selector fixtures. No already-covered discharge/replacement/split. Accepted helper/AI/Mini App tests do not invoke these Telegram callers. Source reconciliation: my_orders opens account hub, not list; account-orders/back call _show_my_orders_list. Test each actual path without asserting the inaccurate wrapper description.

## Files and source
handlers_user.py: my_orders/cb_account_orders at 2604–2621; _my_orders_items through cb_service_history at 2671–3467. Production read-only.
New tests: tests/integration/test_composite_telegram_service_reads.py.
Review tools: briefs/review/T050jz-ka/{variants,verify,collect_suite,offline,compare}.py and JSON evidence.
Existing .gitignore sufficient; no extension hooks; bash prerequisites pass, read-only checklist 26/26. Root binding /home/nojan/projects/shopvpn-develop/Shopvpn, branch 001-composite-subscriptions-impl, clean bfb272106be1ec1212b217c32688acb83487aae8, origin0behind/16ahead; supplied concatenated ROOT does not exist. No worktree/push.
Open points: None.

## Reviewer verification
Type test-only. Sensitive tests owner-written. Actual independent callbacks and selectors, actual owned SQL; projections of custom/config/order metadata in dict/sqlite, no composite child storage fabrication. Selected composite must refuse before provider/subscription/link/QR/history boundary; list hides composite actions retaining legacy sibling. Explicit ValueError composite_unsupported is the scratch reference refusal contract (not production API design). Legacy missing/legacy markers assert exact boundary arguments, disclosure and unchanged SQL. Unrelated composite sibling must not block legacy; account hub remains informational.
121 new cases. Production baseline 71 pass/50 exact expected failures: 32 refusal,16 list filtering,2 unrelated-list filtering; no collection/setup failure. Exact failures saved in expected_failures.json.
Reference adds only record-predicate dispatch in callers and list filter. No substitution of function under test; synthetic provider, subscription fetch and QR byte construction are downstream boundaries. T029 31 characterization cases reused. Critical mutants independently remove each caller guard, each metadata predicate and list filter; overstrict caller/list variants; wrong exact detail/inquiry/links/QR/history argument variants. Every actual failure/reason inspected before acceptance; no score alone.
Baseline inherited offline-failures.json from T050jx-jy; all 122 pins match (121 inherited plus batch64 final). Full offline suite once for combined packet: independent full collection + two disjoint file partitions; exact merged IDs/stable reasons/protected hashes. Execution deadline1800/grace15; own literal thread mcp:launch:e90b580221073c94ad348c1d4bc0d8c9658c05e8c7aa9b080155da2bbfd8eff6 mandatory CLI preflight. Reviewed quiet wrapper execs exact installed /home/nojan/.local/bin/t3 --log-level none preserving all arguments.
Run record: pending; manifests/results/logs and exact source/test/tool hashes recorded in run-inputs.json after completion. Source-only unique scratch, synthetic database and explicit scratch pytest basetemp. No acceptance yet.

Initial run 0d94d477e4674853ab15088d461ade28: source unchanged,136reference/22kills reviewed individually. ENTIRE campaign superseded by test additions (pending-order branch and publication ordering), zero counts reused. Preserved source/test/tool/evidence identities in superseded-* and run-inputs.json. Initial pending legacy assertion corrected against actual service_detail_kb: only mo_back, not a nonexistent self-link; no campaign launched on that intermediate fixture.

Replacement adds six independent late-publication mutations; 28 required mutants total. Full replacement reference includes121new+31T029.

Accepted reference/mutations:799ffefef67a473cb6f885dacf50053f,152passes(121new+31T029),28valid independent kills,138.786s. All failures map to intended guard/predicate/publication/order or exact argument assertions; overstrict variants fail permitted legacy cases. No invalid/surviving mutants. Hashes and reconstructed generated identities checked; scratch deleted. Run directory/exact command/deadline/log/revision/diff/source hashes in run-inputs.json. Offline pending.

Offline b965d0b912ed4093932830b4dc69ee0e EXCLUDED ENTIRE run:19547uniqueIDs/exact declared failures matched except unchanged T014 concurrent fallback characterization: one admin notice rather than two. Existing hold_first_two barrier precedes actual DB reads, so first sender can save before second reads; source review establishes timing-dependent fixture. No tested source change, no waiver or assertion weakening. Saved exact failures and log hashes/tails; scratch removed. Whole suite rerun justified by diagnosed characterization race, no counts reused.
Isolated unchanged concurrent fallback test passes:1pass/0.14s after source-based diagnosis. No production or characterization edit.

Final offline accepted fc18fa8c3c144145ad8cc0102dde3c5d:15070pass/4477exactdeclared/19547unique IDs;1100.98s. All588characterization+53providerfactory pass. Disjoint partitions equal independently collected IDs/hash, no errors/skips/regressions. One earlier entire offline excluded for diagnosed unchanged legacy race; replacement uses identical tested source. All logs/results/source identities reviewed, scratch cleaned, no counts reused. All source/test/tool lines reviewed. #17/#18 accepted unsplit; #19/#20 still assigned, batch not complete.
