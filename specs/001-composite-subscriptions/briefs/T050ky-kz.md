# Brief T050ky-kz: B02 P03 own payment approval callers C04/C08

- **Status**: accepted
- **Tasks**: T050 corrective-plan B02 P03 only; parent remains unchecked
- **Packet type**: test-only
- **Orchestrator**: actual inherited/returned codex/gpt-6.1-sol/high, supported by searched capability catalog; executedModel null. Recommended Sol/high for bounded T050 behavior.
- **Coder**: none; all money/actor/FSM tests and references owner-written. No nonsensitive remainder.
- **Tests written by**: orchestrator

## Goal

Observe actual authenticated POST approve-payment and independently dispatched senior resreq_payok before their own claim, audit, requester FSM and downstream grant. Reuse accepted C05/C09 executable admission dependencies without counting them as new caller proof. Preserve production unchanged.

## Rules

1. “Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic.” [spec FR-081]
2. “Mini App, reseller tenant/supply/self-service, AI shortcuts, fixed inventory, gift/custom/add-on/automatic-renewal and legacy transfer entry points must explicitly reject composite requests before side effects.” [contracts/application.md:25]
3. “For each caller `f`, required independent reference mutations are `omit_f` (remove only its admission), `late_f` (move admission just after its first listed effect), and `strict_f_legacy`, `strict_f_missing`, `strict_f_unrelated` (reject each permitted control).” [corrective-plan.md uniform contract]

## Files and interfaces

Create tests/integration/test_composite_payment_approval_callers.py and review/T050ky-kz owned evidence/tooling. Read-only admin_panel/server.py api_approve_reseller_request_payment at4387; handlers_admin.py nested cb_resreq_payok at6125 and actual finalizers; database.py approve_reseller_request_payment at7912. Actual SQL status awaiting_payment_review→awaiting_bot_info→completed only for none. HTTP admin2 owner session, Telegram senior9001, requester6101, sibling6102. Selected product1 quantity4, sibling2 quantity2, price12000; dedicated and none only.

## Tests

Approval own claim: 2 transports ×2 modes ×4 markers (legacy/missing/unrelated/composite) =16. Web encoded actual compact list first/second composite and3 permitted controls=5. Total21 primary cases. Real SQL claim/audit observed at invocation, no canned success. Snapshot sibling SQL and requester FSM. Dedicated persists waiting_bot_token/request ID before token notice; none reaches actual dependency finalizer and completion before notices. Encoded list admission inspects actual payload but retains accepted decoder[] and primary-only grant. No new parser repair or generalized product representation matrix.

## How to check

Use .venv/bin/python review/T050ky-kz/verify.py via installed runner timeout1800/grace15. All21+16dependency reference cases pass; each independent mutant fails intended assertion, never500/setup error. Full five-suite once on final packet via copied accepted complete-collection harness; baseline exact4747 inherited failure IDs and stable reasons from P01 offline-failures.json, plus new named T052 omissions.

## Out of scope

Production, contracts/spec/skill changes, unrelated fixes, T051–T053 implementation, later B02 P02 until P03 accepted, B03+, push/worktree/new threads. Preserve original36/GAP01 and all17 excluded untracked files in entry.json. All source review is owned here.

## Open points

None.

## Reviewer verification

Baseline9f97da8c791f521b9c59ff82cafeb52fa3fb799f, branch001-composite-subscriptions-impl, root checkout; tracked/index clean at entry. Checklist requirements26/26; hooks absent; prerequisites executed through bash because installed script lacks executable bit. plan source layout read. Authoritative reconciliation: corrective plan uniform/C04/C08 and closure matrix/gaps/record-review; exact bytes pinned reanchor.json. Accepted P04 finalizer guard only dependency. Own upstream guards separately mutate omission/late/reason/strict controls; each claim, actor, audit action/details, FSM owner/request/state, recipient and ordering assertion gets targeted mutation. Whole-run exclusions never count. All new/changed cases require reference pass; actual production composite failures T052.

Protected inputs: entry.json hashes/status17 original untracked; historical closure and accepted evidence read only. Runs pending. Each saved manifest/result/log will be independently reviewed and acknowledged. Reproduce with pinned scripts/reference source identities recorded evidence.json/full-inputs.json. Unique source-only scratch and synthetic SQL/FSM; no network.

## Delegation log

Direct owner work, no child. Own literal notification target mcp:launch:2bf7ae7b2bb1e5d807a276026c9c742561500192327c0bd90e7d9ad393239f1f. Returned thread root binding and executedModel=null preserved.

P03 campaign accepted for reference/mutation at a2e413d1415d4a7790a5dc2d9ee3518d:37reference executions=21primary+16P04dependency;37valid independent kills. All generated identities reconstructed, intended assertions reviewed. First campaign3e44416776be4e21ba9ab6bfa7755d78 wholly superseded, zero counts. Exact manifests/results and outcomes in campaign-review*.json; full suite pending, declared6newT052 composite own-claim failures. No production change.

Accepted P03 full926fdaa1a4954540bf73711195f499fd (1102.745s):20310unique IDs,15557passes+4753exactdeclaredfailures(4747inherited+6newT052);588characterization+53providerfactory,0errors/skips/reasonmismatches. Exact independent collection/hash/XML/reasons/tool/input review in full-run-review.json. source_changed=false. Both accepted runs and superseded run acknowledged. Scratch cleaned. P03 accepted unsplit C04/C08,2families/2boundaries; no production changes. Next authorized P02 C03+C16 only.
