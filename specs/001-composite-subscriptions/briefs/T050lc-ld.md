# Brief T050lc-ld — B03/P05 Telegram review and quotation

- **Status**: accepted
- **Tasks**: T050 corrective-plan B03/overall72, P05 C06+C07 only, test-only.
- **Orchestrator**: codex/gpt-6.1-sol/high, actual inherited and returned metadata confirmed. Recommended Sol/high: bounded actual handler continuations with existing synthetic SQL harness. executedModel=null, not inferred.
- **Coder**: none; no nonsensitive remainder. Owner writes sensitive authority/money/FSM tests, references, mutations and acceptance.

## Goal

Observe actual registered senior review callbacks and independently resumed price, method-toggle and confirm entries before their own effects. Production remains unchanged; T052 owns missing guards. P06 C13+C14 follows only after P05 acceptance/commit; no other family or closure audit is authorized.

## Rules

“Server-side checks MUST reject unsupported Mini App/reseller-store/supply/direct endpoint paths and unauthorized staff/customer actions, rather than merely hide controls.” [spec.md FR005]

“Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic.” [spec.md FR081]

“Existing legacy surfaces remain compatible.” [spec.md NG01]

Committed corrective-plan.md uniform contract and C06/C07 at lines98–127 govern the finite cases. Review pending_review as senior9001, unclaimed approve and same-admin claimed panel/continuations. Independently dispatch resreq_approve:<id>, resreq_panel:<id>:<panel>, waiting_price message12000, rrpm:t:0 and rrpm:ok. Composite refusal precedes claim/prompt, FSM writes and confirm clear. Explicit legacy, missing discriminator and unrelated composite controls retain exact real SQL/FSM/actor/method/panel/audit/recipient/payment callbacks and operation ordering. Toggle and confirm require independent upstream admissions. Confirm actually clears before quote; older gap prose is superseded by the committed explicit clarification. Fixed-tier only, no commission/discount crossproduct. No parser change.

## Files and interfaces

Create tests/integration/test_composite_telegram_review_quote.py and briefs/review/T050lc-ld/{entry.json,variants.py,verify.py,quiet_t3.sh,evidence.json,expected_failures.json,full.py,full-config.json,full-inputs.json,offline-review.json,offline-failures.json} plus reviewed acceptance evidence. Update only this brief and a T050 accepted subentry at acceptance.

Read-only production: handlers_admin.py cb_resreq_approve:5822, cb_resreq_panel:5845, process_resreq_price:5863, _resreq_show_payment_methods:5905, cb_resreq_payment_methods:5959. Interfaces retain actual registered router/FSM and real Database claim/quote/status/audit methods. Synthetic Telegram transport only; existing product projection changes only service_kind and preserves mapping access/SQL effects.

## Tests and checks

Owner-written test_review_quote_boundary has 20 primary cases: five independently dispatched entries × explicit legacy/missing/unrelated/composite. All unrelated conditions valid: enabled gold fixed tier, positive selected auto product, active nonwallet catalog method, panel, owned stored request and synthetic sibling. Approve observes real claim, actor9001 and panel callback after claim; panel observes exact request/panel/waiting_price before prompt; price observes12000/method FSM before menu; toggle observes exact removal and markup after write; confirm observes exact quote SQL price/status/reviewer/panel/methods, audit, cleared FSM and customer callback/recipient/order. Composite observes zero own effect, unchanged SQL/FSM, no actionable publication and explicit reason.

Production must have exactly five intended T052 missing-admission failures, by exact ID/reason in expected_failures.json, all other cases pass. Every new case must pass executable scratch reference. Per-entry omit/late/reason/strict legacy/missing/unrelated mutations plus exact effect/argument/order mutations must fail relevant assertions. No exceptions/setup/timeout/noop count as kills.

How to reproduce: project .venv/bin/python briefs/review/T050lc-ld/verify.py via installed verification_runner, then full.py via runner; both paths relative to specs/001-composite-subscriptions. Runtime --timeout1800 --kill-grace15; actual owned literal notification thread, reviewed quiet CLI wrapper, network deny and explicit scratch pytest-state. Exact commands and hashes in manifests/evidence.

Out of scope: production/spec/contracts/skills changes, other tests, T051–T053 implementation, ordinary composite payment/full renewal/topups/invite relationships, T192/T211–T214/live/release/G-P obligations. Preserve all17 excluded untracked files and every unpublished commit. Main T050 stays unchecked.

Open points: None.

## Reviewer verification

Baseline5388ed3dc507bbb94ebe34ce96c1b615aa780306; B02 accepted exact20325 IDs,15569pass+4756declared, all588characterization+53factory. B02 complete failure ledger reused by identity, no historical execution counted anew. entry.json pins original17 paths/hashes and own identity. Source reconciliation: committed corrective-plan.md/json, complete-matrix.json relevant source entries, remaining-gaps.md GAP06, record-review.md, B02 accepted/accounting/settlement, actual handler bodies and FR005/FR081/NG01. Prior SQL/helper tests do not establish these upstream admissions.

Reference variants.py inserts bounded selected fixed-product discriminator guards in real bodies in unique source-only scratch; actual downstream SQL and rendering remain real. Toggle resolves persisted request independently; confirm guards before clear. Guard references are test-only, not production fulfillment. No accepted dependency primary cases counted.

Mutation mapping: entry-prefixed omit/late/reason/strict_* → composite unchanged own effects/FSM/prompt and permitted-control assertions; approve actor/target/panel_callback/order → exact claim and persisted-at-prompt; panel request/panel/state/order → exact FSM and persisted-at-prompt; price amount/order →12000 FSM and menu snapshot; toggle selection/order → exact stored selection before markup; confirm target/price/panel/actor/methods/clear/audit*/recipient/callback/order → exact SQL/audit/notice snapshots and payload. No independent upstream guard aliases.

Initial4.47s direct targeted diagnostic excluded from acceptance: transport double lacked edit_reply_markup and real quote includes nested status event. Fixed only new test fixture, no production edits. Preflight rejected invalid late-toggle indentation before any campaign; corrected, all56 transformations parse and differ. No campaign count from preflight/diagnostic.

Verification run9f615dfd5c1a4b50abc3732a1ea04d20 pending; directory /home/nojan/.local/state/shopvpn-verification/9f615dfd5c1a4b50abc3732a1ea04d20, manifest.json/result.json/check.log; exact command/deadline/grace/input fingerprints retained there. No acceptance or completion claim until reviewed reference/mutation and complete offline evidence, exact identities/reasons, immutable tested inputs and runner acknowledgement.

Delegation log: direct owner work, no children/delegation/request.

Campaign9f615dfd5c1a4b50abc3732a1ea04d20 excluded wholly, zero counts reused. Result175.087s exit1, source_changed=false. panel_order survived because seed already had waiting_price, masking delayed set_state. Owner corrected initial panel/approve state to preserved; exact final waiting_price and persisted-at-prompt assertion unchanged. Source campaign/evidence snapshots retained as v1-excluded. All prior counts in this attempt are excluded; rerun entire campaign on corrected tested identity.

Campaign499239f83f1442a09a1092cba8c0ed5d excluded wholly, zero reused counts.187.445s exit1 source_changed=false. panel_order now caught. confirm_audit_order invalid: moved audit before local percent_log initialization, raising UnboundLocalError. Move initialization with audit, preserving valid inputs; unrelated exception is not a kill. Owner additionally observes FSM at real quote entry and asserts clear precedes persistence; new confirm_clear_order mutation verifies that edge. Entire campaign reruns, not partial count reuse.

Reviewed campaign736db7299afa4bbb8533640eca3eb066:194.246s, source_changed=false,20reference passes/0dependency recounts,56valid assertion kills, production15pass+5exact declared T052 IDs/reasons. Independent generated source/input hash reconstruction and selected failing assertion review in campaign-review.json. Runner acknowledged. Complete offline runada3ac1100be4127bbf242bdd1ce6875 pending at /home/nojan/.local/state/shopvpn-verification/ada3ac1100be4127bbf242bdd1ce6875; manifest/result/check.log pin exact command/routing/deadline1800/grace15. No acceptance pending review.

P05 acceptance: complete offline ada3ac1100be4127bbf242bdd1ce6875 passed1244.984s source_changed=false,20345unique cases/hashcbd66608aa39818ed61f9faa19ea3a2d4fef57ba343d6b03fa3dece523e84eac,15584passes+4761exact declared(4756inherited+5newT052),588characterization+53factorypasses, zero errors/skips/reason mismatches. Independent XML/collection/partition/input/diagnostic hash review in full-run-review.json. No race/waiver. Original17excluded untracked hashes/status retained. New tests and reusable artifacts reviewed line-by-line; no production/spec/contracts/oldtests changed. Artifact-only acceptance edits leave tested bytes unchanged; no rerun needed. Accepted C06+C07 unsplit,4primarysourceboundaries with5independent branch entry observations. P06 remains; no B03 completion yet.
