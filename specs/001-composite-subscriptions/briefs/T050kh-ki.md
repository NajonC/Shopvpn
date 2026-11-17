# Brief T050kh/ki: renewal crypto and independent gateway invoice admission
- **Status**: accepted
- **Tasks**: T050 partial, original Astra #25/#26, BATCH67 packet A
- **Packet type**: test-only
- **Orchestrator**: actual/recommended gpt-6.1-sol/high; established bounded caller isolation
- **Coder**: none; sensitive money/publication tests owner-written; no nonsensitive remainder
- **Coder options**: supported codex/gpt-6.1-sol/reasoningEffort high confirmed; no delegation necessary
- **Tests written by**: orchestrator

## Goal
Observe all four independent invoice callbacks before incompatible legacy invoice effects. Reuse accepted provider helpers and #24 renewal target/card fixtures; do not ban approved full composite manual renewal. Exactly two normal families, combined by shared order/selector/invoice interfaces. No discharge, split or replacement.

## Rules
1. "Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic." [spec FR-081]
2. "The owner MUST be able to review and approve/reject composite manual payments through both existing Telegram receipt workflow and web admin." [spec FR-014]
3. "Every legacy path listed in T051–T053 rejects a composite product, order or subscription with an explicit reason before any side effect" [tasks T050, subject to approved channels/positive later dispatch]
4. "Customer-built nodes/allowance/duration, unlimited/no-expiry composites, non-30-day paid launch presets, automatic renewal and standalone data/time add-ons are deferred." [spec NG-02]

## Files and interfaces
Create tests/integration/test_composite_telegram_renewal_invoices.py and reviewer artifacts in briefs/review/T050kh-ki. Read-only handlers_user.py:3740–3852: cb_pay_crypto_renewal, cb_pay_abangateway_renewal, cb_pay_blupal_renewal, cb_pay_noapay_renewal(call,state). Actual router registration, order/target selectors and database remain exercised. Provider create_invoice_for is the synthetic remote boundary; crypto returns invoice_url, Aban/BluPal invoice_id/payment_url, Noapay invoice_token/payment_url. Actual SQL invoice lookup uses selected rather than decoy row. No production edits.

## Tests / How to check
Already owner-written; no coder changes. Run .venv/bin/python -m pytest tests/integration/test_composite_telegram_renewal_invoices.py --network=deny -q.
64 cases: 32 exact production passes and 32 intended missing T052/T053 admission failures, exact IDs/reasons in expected_failures.json. For each entry, dict/sqlite projections independently mark renewal/custom/config/associated order; assert explicit composite_unsupported before invoice, Telegram, FSM, remote effects and SQL changes. Missing/legacy target markers and unrelated composite remain allowed. Full invoice assertions: tenant synthetic-main, BUYER, order/reference, net 2000, exact renewal title, payment URL, provider-specific status callback, retained SQL/FSM. Absent/approved orders refuse without invoice; typed provider error publishes only warning. No extra protocol or exhaustive fault campaign.

## Out of scope / Open points
T051–T053 production implementation, positive payment/receipt association T211–T214, G-P/live/release, durability, compensation, concurrency and authority closure. Open points: None.

## Reviewer verification
Baseline clean 504c382d787cfd8409586b5efcbad61b0640eb59, 0 behind/20 ahead. prerequisites passed; checklist requirements.md 26/26; no extension hooks or AGENTS files found; existing Python/secret/runtime ignores sufficient. plan source layout, tasks T050–T053, spec FR005/014/081, NG01/02 and committed remaining inventory independently reconciled. Existing 4563 exact failures inherited from T050kf-kg/offline-failures.json. Protected tracked hashes and 126 inventory pins preserved.
Reference variants.py injects narrow prelegacy guards at actual entries; helpers remain actual; no positive composite dispatch claimed. verify.py exports source-only unique scratch with synthetic DB and explicit --basetemp, checks imports, independent generated-source hashes and failure IDs/reasons. Provider/Telegram transport synthetic; supporting fixtures reused without claiming implementation. Mutants remove each caller/order/target guard, move admission after publication/invoice, overreject legacy, alter invoice amount/owner/reference, remove item discriminators. Expected relevant assertion/DID NOT RAISE or overstrict composite_unsupported only; no invalid failures accepted. T029 included in reference. Full suite full.py independently collects all five suites and compares exact IDs/reasons through disjoint partitions against inherited plus new declared identities. Required runner timeout1800/grace15, literal own thread preflight; exact commands/revision/diff/log/artifact hashes retained in run-inputs.json after completion.
Verification runs: pending launch. No source edits during run. Cleanup and final results pending.

## Delegation log
Direct owner work only; no genuine nonsensitive coder remainder.

Pending reference/mutation run ae67c1d6d7b84c43bb9d6b8c6ba5dcc1 at /home/nojan/.local/state/shopvpn-verification/ae67c1d6d7b84c43bb9d6b8c6ba5dcc1. Exact command .venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kh-ki/verify.py; timeout1800/grace15; check.log and manifest.json pin revision/diff and three tested artifacts. Mandatory CLI target preflight passed for this worker's literal thread. Await completion; do not duplicate.

Reference accepted: 95 passes (64 new +31 T029), 39 valid independent kills; each generated identity reconstructed and exact intended failure reviewed. source_changed=false, all hashes match; owned scratch absent. No exclusions/survivors/invalid counts. Full offline next.
Pending complete offline run 63d87c6e19bd4557bffcb47633670fb6 at /home/nojan/.local/state/shopvpn-verification/63d87c6e19bd4557bffcb47633670fb6; command .venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kh-ki/full.py, timeout1800/grace15. Manifest/result/check.log retain exact inputs/deadline and hashes; own literal CLI preflight passed. All five suites independently collected and partitioned without omitted tests. Await completion; no duplicate launch.

Final offline accepted: 15,250 passes +4,595 exact declared failures, 19,845 unique IDs; 1202.593s. All588 characterization and53 provider factory passed. No errors/skips/regressions; unchanged identities/source_changed=false. Logs/XML hashes and tails retained; scratch/XML deleted. 64new=32pass+32missing T052/T053,95reference,39validkills. All lines reviewed, no production changes or requirement weakening. No superseded/excluded runs. Packet responsibilities settled; next #27+#28 only.
