# Brief T050jj-jk: catalog/quantity and coupon continuations
- **Status**: accepted
- **Tasks**: T050 only, Astra original ledger #1 + #2 (two normal families).
- **Packet type**: test-only
- **Orchestrator**: actual/recommended codex/gpt-6.1-sol/high; bounded caller tests reuse accepted harness.
- **Coder**: requested codex/gpt-6.1-sol/high supported; no genuine nonsensitive remainder, no delegation.
- **Tests written by**: orchestrator (prices, coupon amounts, FSM effect ordering).

## Goal
Establish independent composite isolation before legacy catalog/pricing/naming and coupon/FSM effects. Preserve ordinary catalog coupon behavior. No positive composite catalog or checkout implementation is claimed.

## What already exists
handlers_user.py _open_product_from_deeplink488–505, _apply_pending_discount660–675, cb_product678–696, _cb_qty_change698–716 and registered qty_inc/qty_dec718–724, cb_enter_code731–736, process_discount_code739–791. Actual closures from actual registered router are invoked. T013 test_buy_start.py establishes legacy checkout/naming but not these admissions; T028 literal checks do not close admission. T050fd/fe ordinary STOCK effects are reused and not repeated. Batch60 source metadata settled=true, no active run/background/requests; source final read. ROOT clean e88a33f91a578ca0161f1ca027f2533cac785dab; all unpublished commits preserved.

## Rules
1. "Every legacy path listed in T051–T053 rejects a composite product, order or subscription with an explicit reason before any side effect, and the T013–T031 characterization suites still pass for legacy rows" [tasks T050].
2. "Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic." [spec FR-081].
3. "Personal checkout names and later bot-label/remote-email renaming are deferred." [spec NG-06; selected clause].
Owner Astra ledger #1/#2 requires independent selection admission before legacy inventory/pricing/naming and coupon/FSM effects. Allowed main-store composite dispatch belongs to T112/T118; explicit isolation ValueError('composite_unsupported') is minimal reference, not a blanket ban on approved manual payments.

## Files
Create tests/integration/test_composite_catalog_coupon_continuations.py and review/T050jj-jk/*; brief only. Production/spec/skills/characterization read-only. tasks.md acceptance annotation only after evidence accepted.

## Interfaces and Tests
42 cases = seven callers × missing/legacy/composite marker × dict/sqlite row. Synthetic discriminator projection over actual DB products; selected legacy with unrelated composite sibling stays allowed. Valid stock5/price100000/wallet20000/coupon30000/quantity2. Increment→3/decrement→1 action keys exact. Real SQL and asyncio.to_thread retained. Fake Telegram/FSM only; no network/HTTP/dispatcher authority claim. Assert composite explicit ValueError before inventory/wallet/coupon reads, messages and state changes; whole DB unchanged. Legacy coupon amount30000/pending result/code/manual pending clear/state reset; valid entry exact state preserved. Direct helper invocation supplements actual caller paths. Existing T013 controls reused for checkout; no duplicate STOCK matrix.

## How to check
.venv/bin/python -m pytest tests/integration/test_composite_catalog_coupon_continuations.py --network=deny -q
Production expected 28pass/14 DID NOT RAISE ValueError (missing T052/T053 admission). Exact IDs/reasons expected_failures.json. Prior 4233 exact failures inherited T050jh-ji/offline-failures.json. Reference + all T013 buy_start, independent mutants, full offline runner. No production fixes, later tasks, live/release gates or fifth family.

## Open points
None.

## Reviewer verification
Requirements reviewed independently: T050–T053, FR-081/SC-012, NG-05/06, plan source layout/receipt scope, owner finite ledger. Checklist requirements26/26 passed; extensions.yml absent; prerequisite invoked with bash after nonexecutable script refused direct invocation. No outstanding real brief found (template status comments excluded). Existing ignore setup retained.
Baseline protected.json pins tracked files; inventory-pins.json pins inherited evidence (114 including latest). Existing inventory precise bounds/concerns retained; historical NEXT superseded by Astra. No families discharged as already covered; #1+#2 combined for shared selected-product/coupon state, not admission/fault doubling. Packet B only #3+#4 remains assigned.
Reference variants.py adds selected product admission at six implementations (qty_inc/dec share actual helper), no shared DB guard masking upstream callers. Source-only unique scratch, real SQL and tests, --basetemp scratch/pytest-state; synthetic DBs under scratch. verify.py reconstructs source/test/tool and each generated mutation hash. Each missing guard and overstrict guard independent; amount/quantity/state mutations. No acceptance from exit code alone.
All money/FSM tests owner-written, no fabricated nonsensitive coder remainder.
Verification pending; runner records appended below. Deadline1800/killgrace15. Own literal thread mcp:launch:2b6728e0e2cdf5be59172fa06577eb8b9d977ee9fabef643162f980c139d1cef. CLI quiet wrapper reviewed: exec exact installed /home/nojan/.local/bin/t3 --log-level none "$@", preserves routing/base and mandatory preflight.
## Delegation log
Direct owner work; no child.

Run d4eebbfbf2d64751ab96d5cc67bde41b pending. Absolute run directory /home/nojan/.local/state/shopvpn-verification/d4eebbfbf2d64751ab96d5cc67bde41b. Exact command/revision/diff/artifact hashes and log path in review/T050jj-jk/run-inputs.json. Deadline1800seconds +15grace. Only review metadata written after launch; tested inputs preserved.

Campaign reviewed:67reference executions (42new+25T013),18valid independent mutation kills, no survivors/invalid/excluded campaign. Source/test/tool/generated-mutant hashes reconstructed; source_changed=false. Scratch deleted. Exact evidence.json retains each relevant failed identity/reason. Developing fixture mistakes excluded, never counted.

Offline cd9f2d0514e14d0bbc35f2f3a6807f78 pending; run directory /home/nojan/.local/state/shopvpn-verification/cd9f2d0514e14d0bbc35f2f3a6807f78. Exact command/revision/diff/artifact hashes/log/deadline1800/grace15 in run-inputs.json. Source/tests/tools preserved.

Offline accepted14699pass+4247exactdeclared/18946total;588characterization+53factory pass. No errors/skips/regressions; exact independent IDs/stable reasons and protected hashes matched.1736.206seconds;source_changed=false. Both runner records reviewed/acknowledged. Final source/test/tool identities preserved; only review/brief/tasks acceptance artifacts changed afterward.
