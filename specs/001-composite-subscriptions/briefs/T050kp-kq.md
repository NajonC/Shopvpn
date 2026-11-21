# T050kp/kq — BATCH69 packet A, original #33/#34
Status: accepted
Packet: test-only; auto authorization. T050 stays unchecked.
Actual and requested orchestrator: codex/gpt-6.1-sol/high, independently confirmed via thread configuration and capability catalog. Behavioral Sol/high routing under effort.md, user explicit override controls.
Tests written by: owner (publication/access and sensitive deletion authority). No genuine nonsensitive coder remainder exists; none invented.

## Goal and requirements
FR-081: “Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic.” T052 requires composite deletion dispatch/refusal before legacy effects. T053 rejects unsupported AI actions before effects. SC-012 preserves legacy observable behavior. NG-06/07 defer reassignment and generic teardown.
Read tasks T050–T053 and spec FR-081, SC-012, NG-02/06/07 independently. Preserve FR-005/014 ordinary manual payment exceptions and all inherited boundaries; no production edits or positive composite workflow.
Original #33: invoke actual ai_chat_receive with synthetic AI actions for regeneration/transfer/deletion. Helpers publish actionable confirmations only. Preserve exact final callback namespace/target; reuse accepted Telegram final deletion/cut/transfer evidence without repeating mutations there.
Original #34: independent admin_panel.server DELETE /api/user-configs/{id} and /api/configs/{id}, genuine session and real SQL. Admit by selected config, actual product and associated order metadata, not numeric coincidence with custom IDs. No fabricated composite child storage. Missing and legacy dict/sqlite projections and unrelated composite controls remain allowed.
Separate AI and web fixtures avoid treating helpers as equivalent callers. Their compact bounded publication/deletion tests and shared offline/reference harness fit one review. No original split, discharged, replaced or added.

## Files and baseline
New tests: tests/integration/test_composite_ai_confirmation_dispatch.py and test_composite_admin_bank_delete.py.
Source reviewed: handlers_user.py ai_chat_receive 5744+, helpers 6156–6220; admin_panel/server.py api_user_config_delete 2632+, api_delete_config 3261+; database.py delete_config/admin_delete_bank_config/get_config_by_id and product/order selectors.
Reusable fixtures: Telegram services, actual dispatch, synthetic metadata row projections, legacy_web session/ASGI harness. No tested function replaced. Telegram/AI external boundaries synthetic.
Baseline 4df6e002b8d22454ec15edd9db649fb2877f8b16, clean branch 001-composite-subscriptions-impl, origin 0 behind/24 ahead. All unpublished history preserved.
Prerequisites pass via bash (script lacks executable bit); checklist 26/26; no extensions; existing ignores sufficient. Initial bank fixture lacked actual assignment fields; explicitly seeded valid assigned/order association before baseline. Development correction is not accepted missing behavior or mutation kill.
Production targeted: 67 cases, 47 pass + 20 exact missing-T052/T053 failures. expected_failures.json pins exact IDs/messages. Inherited full suite baseline: T050kn-ko/offline-failures.json.
Open points: None.

## Reviewer verification
Owner writes/reviews all lines. No delegation needed for owner-sensitive tests. Do not edit reviewed inputs while checks run.
AI 5 caller/source pairs × missing/legacy/composite × dict/sqlite + 5 unrelated controls. Composite explicit reason before actionable publication; generic conversation/reply/ai_end permitted. Legacy exact callback and nonmutation DB comparison.
Web 5 route/source pairs × marker/representation + 2 numeric-namespace controls. Refuse before delete/audit with 403 composite detail, no SQL change. Legacy exact target deletion, order hidden only for last assigned bank config, exact audit action/detail/actor/target and retained custom row. Bank fixture has valid assignment; inventory is actually unused.
Reference in variants.py adds minimal caller-local guard only; selected config/product/order lookups retain actual associations, synthetic metadata only. AI shared admission predicate reused from accepted #31/#32, independent helpers guarded. Web guard is route-local, not substituted for route execution.
26 transformations: reference + 25 independent mutants, removal/overstrict/early action, individual metadata discriminator omissions, wrong deletion target and wrong audit action. Relevant intended caller/assertion/messages must be reviewed; setup/type errors never kills.
Source-only unique scratch, synthetic DB and explicit actual basetemp; no secrets/config/.git. verify.py hashes source/tests/tools and records each source variant, IDs/messages. All 67 new cases + 31 T029 reference controls must pass.
Full offline: independent full five-suite collection and two disjoint file partitions, merged exact IDs/reasons and protected hashes. One complete suite for packet A. Runner timeout1800/grace15, mandatory validated own-thread CLI, saved manifests/results/logs and acknowledge each reviewed record. Closing audit required; separate T050 closure audit excluded.
Review tools under briefs/review/T050kp-kq; run-inputs.json will preserve run records; inventory pins preserve all 129 inherited pins plus BATCH68 final inventory.

## Runs
All required packet evidence reviewed; closing audit passes.
- Reference/mutation run ced35f9514c546768c96bbd0508a4c60, absolute directory /home/nojan/.local/state/shopvpn-verification/ced35f9514c546768c96bbd0508a4c60; command .venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kp-kq/verify.py, timeout1800/grace15; log check.log in run directory. Own literal thread preflight validated; pending review.
- Reviewed/acknowledged ced35f9514c546768c96bbd0508a4c60: 98 reference passes, 25 valid independent kills, source_changed=false. Each generated source identity and failure ID/message reviewed. Missing AI predicates fail the matching caller/source; overstrict AI fails valid legacy; early publication fails generic-only assertion. Web removed/discriminator predicates fail matching composite HTTP 403; overstrict fails valid legacy 200. Early audit mutants fail exact legacy delete→audit sequence, which independently checks same caller's order; wrong ID fails positive target-absence assertion; wrong audit action fails exact action tuple. No TypeError/setup/timeout used. Scratch removed. Exact saved commands/source/log records in run-inputs.json. No excluded campaign.
- Full offline run 83a0400ffe8840069256134a1d85d571 pending; /home/nojan/.local/state/shopvpn-verification/83a0400ffe8840069256134a1d85d571, command .venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kp-kq/full.py, deadline1800/grace15, check.log in run directory; validated own-thread CLI.
- Full offline 83a0400ffe8840069256134a1d85d571 reviewed/acknowledged: 15,472 passes + 4,721 exact declared failures = 20,193 unique cases. Independently collected full five-suite ID hash matches disjoint file partitions. 588 characterization and 53 provider-factory pass; no errors/skips/regressions. Elapsed1124.955s. Manifest before/after identical, source_changed=false. Synthetic scratch deleted after XML/log hashes/tails retained in offline-review.json. No excluded/superseded campaigns or suites. Test-design review found no further required matrix; final callback evidence and broader web routes retain inherited scopes.
