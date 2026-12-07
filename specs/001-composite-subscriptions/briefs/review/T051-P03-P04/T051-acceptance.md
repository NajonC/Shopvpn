# T051 implementation acceptance

Accepted scope is T051 only, including findings 1 and 5. P01/P02 remain at their
accepted commits `9f226b96355cf50d9c2ba0b1904b00887a2836d3` and
`637fd2cb048ba8d460112f2df67f41ad27522d63`. This batch accepts P03/P04 against the
combined final production tree. T052/T053 entry points and the later final
independent feature review were not performed.

| T051 obligation | Production behavior and evidence |
| --- | --- |
| Shared identification usable by T052/T053 | Accepted `composite/identification.py` unchanged; dict/SQLite rows, direct row/product markers, typed custom/test products, originating orders, both bank links and current-owner filtering. P01/P02 tests remain passing in final suite. |
| Direct renewal refuses before provider/expiry effects | Accepted `renewal_engine.execute_renewal` unchanged, including null `configs.order_id` with same-owner reverse `orders.config_id` and parent-product markers. Ordinary missing/foreign target expiry-helper traces retained. |
| Expiry and volume helpers/native workers | P03 resolves backing service before subscription fetch, discount creation, sends or marks, including the no-owner mark. Explicit worker source flags and old direct four-argument calls are supported. |
| Automatic renewal | P03 classifies each native custom candidate before low-wallet send/date mark, provider dispatch, debit, local renewal/history or success notice. Later ordinary candidates still process. |
| Connection-alert helper/native worker | P04 classifies before no-owner exit, subscription fetch, sends and flags. Both connect and no-connect thresholds and ordinary send failures remain characterized. |
| Stock-alert helper | P04 refuses before count, threshold, latch/reset, admin selection or sending. If the early product helper fails, raw read-only metadata still classifies composites; ordinary products retain their original post-latch name-read failure. Raw lookup failure cannot authorize legacy effects. |
| Real transfer and ownership | New `test_composite_native_transfer_workers.py` uses actual `transfer_custom_config` and unpatched SQL selection. Former-owner-only order/stock-product/custom-product markers permit otherwise eligible new-owner expiry/volume/connect/no-connect notices and funded/low-wallet automatic-renewal behavior. Current-owner origin markers block all relevant effects. Purchase history and former-owner wallet remain intact. |
| Unassigned bank linked purchases | Native expiry/volume candidates have both forward/reverse links and order/product-only markers. Composite-linked rows remain byte-for-byte unchanged before a no-owner mark; ordinary rows retain their legacy mark. |
| Legacy compatibility | All 588 characterization and 53 factory cases pass. T018 custom-volume stock-table marking remains unchanged. Missing product, threshold/repeat/restock/fault boundaries retained. Two newly discovered ordinary wallet stock fault regressions were fixed without changing any existing expectation. |
| Explicit refusal and opacity | Fixed composite/renewal/volume/auto/connect/stock warnings or accepted engine error precede effects. Refusals do not include selected credentials, links or names. |

The final run `7b486772c5114c9d8c98f471e37c91b8` passed. Independent
[reconciliation](reconciled-offline-review.json) replays every raw JUnit and the
independently collected union: **23,408 unique = 17,551 passing + 5,857 inherited
T052/T053 failures**, zero new failures/errors/skips. Eight partitions are
disjoint, each has `NOFILE=1048576`; source/test/tool/dependency/runtime pins match.
All **50 new cases pass** and all **116 inherited T051 failures resolve** (63 P03,
53 P04). No T051 failure remains. Batch 1's 14 resolved engine failures remain green.

[Resolved identities/reasons](resolved-failures.json),
[why each resolved](resolved-task-map.json),
[remaining exact reasons](offline-failures.json), and
[remaining task routing](remaining-task-map.json) retain exact per-case evidence.
Remaining routing is 3,876 T052, 1,574 T053 and 407 shared T052/T053. All 22 changed
inherited reasons match the independently reviewed before/after ledger in
[reviewed-reason-changes.json](reviewed-reason-changes.json): the stock helper stops
its effects while upstream fulfillment still acts, so those callers remain T052.

The final production mutation campaign has **434 clean baseline passes and
32 valid kills**, zero survivors/invalid runs. Missing, late and wrong-source
guards; forward/reverse/current-owner resolution; over-strict ordinary/foreign
origin refusal; and metadata fallback are exercised against actual production in
unique source-only scratch. Every raw failing assertion was reviewed for relevance;
no setup/import failure counts as a kill. Definitions, input pins and raw diagnostic
hashes are in [mutations.py](mutations.py) and
[mutation-evidence.json](mutation-evidence.json). Owned scratch directories are gone.

Four runner records are terminal, reviewed and acknowledged:

- `095b0fdb88b74064b0c233de4386d427`: mutation-message parser failure; full suite not started; excluded, zero accepted credit.
- `9ae26c95572d4e32b2237f1de26ada19`: parser omitted an expected `DID NOT RAISE` format; full suite not started; excluded, zero accepted credit.
- `532bc4a232b64f0b8652b989cc42393b`: complete pre-fix suite and 30 kills; discovered two ordinary product-read/latch regressions; excluded from final-tree credit and preserved in its own directory.
- `7b486772c5114c9d8c98f471e37c91b8`: accepted final tree, 32 kills and complete suite, raw reconciliation passed.

Both Hydrogen/xhigh coder tasks completed in one round each, with no child,
question or approval remaining. The orchestrator made the documented stock
compatibility correction and owns all sensitive tests, source review, mutations,
reconciliation and acceptance. No further worker, coder or runner is pending.

[Preservation](preservation.json) verifies the entry's 5,047 tracked paths, all
17 historical untracked exclusions, prior evidence and all 12,002 restored files
(1,241,807,891 bytes). Only the three authorized caller modules and tasks.md differ
from the tracked entry. Root checkout/local commits only; no pushes, worktrees,
environment/skill edits or live service checks. No blockers.
