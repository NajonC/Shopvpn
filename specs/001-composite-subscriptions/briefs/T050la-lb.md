# Brief T050la-lb: B02 P02 web quotation and request termination C03/C16

- **Status**: accepted
- **Tasks**: T050 corrective-plan B02 P02; T050 main remains unchecked
- **Packet type**: test-only
- **Orchestrator**: actual codex/gpt-6.1-sol/high inherited/returned; supported in capability search; executedModel null. Recommended Sol/high for bounded T050 behavior.
- **Coder**: none; sensitive price, authority, SQL/FSM tests owner-written; no nonsensitive remainder
- **Tests written by**: orchestrator

## Goal

Observe authenticated actual POST quote, reject and cancel, each independently before own persistence/audit/publication and applicable requester FSM clear. Exactly two normal families, three primary boundaries, one combined P02 packet. Production unchanged.

## Rules

1. “Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic.” [spec FR-081]
2. “Mini App, reseller tenant/supply/self-service, AI shortcuts, fixed inventory, gift/custom/add-on/automatic-renewal and legacy transfer entry points must explicitly reject composite requests before side effects.” [contracts/application.md:25]
3. “For every independent caller: selected composite must give an explicit unsupported-composite reason (HTTP non-500 refusal or Telegram alert/message), with zero invocation of each listed forbidden downstream effect and unchanged persisted target/siblings/FSM; classification/ownership reads needed to decide admission are allowed.” [corrective-plan uniform contract]

## What already exists / files

Read-only admin_panel/server.py api_quote_reseller_request4339, api_reject_reseller_request4779, api_cancel_reseller_request4799; database.py real quote/reject/admin_cancel methods at7885/7904/7810. Reuse accepted initial_supply/fulfillment fixture for real signed admin2 owner, synthetic SQL/FSM and actor/tenant. New tests/integration/test_composite_web_request_decisions.py, owned review/T050la-lb sources/evidence and this brief only plus accepted T050 subentry and finite B02 accounting. Historical closure/accepted evidence and17excluded untracked files preserved.

## Interfaces and tests

15 new primary cases: three actual routes ×5 markers (explicit legacy, missing discriminator, unrelated composite, volume_credit nonfixed, selected composite). Each independently authenticated selected request1 user6101, sibling request2 user6102, product1 qty4, valid panel, no masking invalid preconditions. Quote pending_review, price12000 enabled actual nonwallet catalog method (not invented); reject pending_review/body kind rejected/trimmed Synthetic review reason; cancel awaiting_bot_info exposes actual crossprocess SQLite FSMclear. No list/representation/status Cartesian expansion: these source callers use persisted selected request and no source decoder. Scratch guard reuses accepted stored selector classification without modifying encoder/decoder.

Positive assertions: exact underlying method arguments; real SQL target/status/reviewer/price/panel/methods/reason; sibling retained. Exact requester FSMclear owner/None/{} and sibling FSM retained; persistence→FSM→audit→notice edges observed at each call. Exact audit actor/action/request/reason and recipient; quote inline resreq_pay:1 callback and12000 text; reject/cancel exact notice strings. Composite explicit403 composite_unsupported before any owned effects or SQL/FSM/publication change.

## How to check

.venv/bin/python review/T050la-lb/verify.py via installed runner timeout1800/grace15;15newprimary reference cases all pass, no dependency test executions. Independent caller omission/late/reason/strict legacy/missing/unrelated and nonfixed mutants; exact target/actor/price/panel/methods/reason/status/FSM/audit/recipient/callback and ordering mutants. All intended assertion kills; no500/setup/no-op counts. One full five-suite after final inputs, exact4753 inherited failures/reasons from P03 plus3newT052 composite admissions. Offline suite independent collection and full XML comparison;588characterization/53factory all pass.

## Open points

None. No cancellation/refund design, production safeguards or parser repair; other tasks/later batches outside scope.

## Reviewer verification

P03 accepted4ebb57e first. Original entry9f97da8; exact17excluded hashes in P03 entry.json. Checklist26/26; hooks absent. Source/requirements independently reconciled with committed corrective-plan.md/json C03+C16, complete-matrix.md/json required_gap caller rows, remaining-gaps and record-review; lower SQL prior tests do not cover independent caller observations. Uniform selected-only guard preserves missing/legacy/unrelated/nonfixed. No accepted family reopened. P03 dependencies are harness reuse only, no primary/dependency doublecounts.

Preflight caught an empty conditional in one generated reorder before campaign launch; repaired transformation, no run/no acceptance counts. Exact generated identities must be reconstructed at review. All full/campaign runs pin source/test/tool/interpreter/dependencies and explicit scratch/pytest-state paths with mandatory CLI preflight to own literal thread. Baseline source identities P03 commit; no network or credentials. Pending saved runs recorded below at review.

## Delegation log

Direct owner work; no children/delegations/worktrees/new top-level threads. Own literal mcp:launch:2bf7ae7b2bb1e5d807a276026c9c742561500192327c0bd90e7d9ad393239f1f.

Pending P02 reference/mutation run bef200408e53439d9926b97068606e6f, absolute rundir /home/nojan/.local/state/shopvpn-verification/bef200408e53439d9926b97068606e6f. Exact command: /home/nojan/projects/shopvpn-develop/Shopvpn/.venv/bin/python /home/nojan/projects/shopvpn-develop/Shopvpn/specs/001-composite-subscriptions/briefs/review/T050la-lb/verify.py. timeout1800/grace15; saved manifest and check.log/result.json control completion review. Reviewed files stable during run.

Reference/mutation bef200408e53439d9926b97068606e6f reviewed:15primary cases pass,56valid independent kills,0dependency executions/invalid/survivors. Every generated source identity independently reconstructed; every failed assertion reviewed against intended rule. source_changed=false; run183.789s; manifest/result/log paths in campaign-review.json. Full pending.

Pending full95627afb16c54d608cc0c1c30acabfda at /home/nojan/.local/state/shopvpn-verification/95627afb16c54d608cc0c1c30acabfda; exact command /home/nojan/projects/shopvpn-develop/Shopvpn/.venv/bin/python /home/nojan/projects/shopvpn-develop/Shopvpn/specs/001-composite-subscriptions/briefs/review/T050la-lb/full.py; timeout1800/grace15. Source/test/tool files stable until callback review; source-only scratch and private evidence path recorded in full-inputs.json.

Accepted full95627afb16c54d608cc0c1c30acabfda1141.072s:20325uniqueIDs,15569passes+4756exactdeclaredfailures(4753inherited+3newT052),588characterization+53factorypasses,0errors/skips/reasonmismatches. Independently reviewed full collection/XML/reasons/input/diagnostic hashes in full-run-review.json; source_changed=false, synthetic scratch removed. All5B02 completed runs acknowledged;1whole superseded campaign zero counts. Full and reference use exact tested test26a908ae204679cc30bd42e17b5a9b6d33259a278ba42545841c86a151e3807e; no tested inputs changed after runs. Accepted P02 C03/C16 unsplit,2families/3boundaries; B02 total4families/5boundaries/2packets,36newprimary+16dependency=52reference executions/93kills. B02-accounting.json independently derives13families/24boundaries/8packets/4batches remaining. T050 unchecked; STOP at settled B02 report.
