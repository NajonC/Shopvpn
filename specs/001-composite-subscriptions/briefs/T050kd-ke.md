# Brief T050kd/ke: service toggle and renewal entry

- **Status**: accepted
- **Tasks**: T050 only; original Astra #21 and #22, first combined packet of BATCH66.
- **Packet type**: test-only
- **Orchestrator**: actual/recommended codex/gpt-6.1-sol/high; bounded legacy callback isolation (effort.md T050 high).
- **Coder**: none; owner implementation. Session-requested codex/gpt-6.1-sol/high is supported/inherited; capabilities and own actual thread provider/model checked. No genuine nonsensitive remainder.
- **Tests written by**: orchestrator; access, owner-scoped mutation and publication.

## Goal
Exercise the actual cb_service_toggle and cb_service_renew_start handlers before incompatible legacy effects. Preserve legacy enable/disable, full-renewal menu and standalone volume/time state. This is one coherent fixture-sharing packet, not admission/fault doubling. No fifth family or production implementation is authorized.

## What already exists
handlers_user.py cb_service_toggle (3207), _process_renewal_order (3463), cb_service_renew_start (3548); accepted reads fixture in tests/integration/test_composite_telegram_service_reads.py. Existing engine/tool/selector evidence does not execute these independent callbacks. No already-covered discharge is claimed. Ancestor exact finite bounds remain pinned in review/T050kd-ke/inventory-pins.json (124 including BATCH65 final inventory; all inherited 123 preserved).

## Rules
1. “Every legacy path listed in T051–T053 rejects a composite product, order or subscription with an explicit reason before any side effect, and the T013–T031 characterization suites still pass for legacy rows” [tasks T050].
2. “Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic.” [spec FR-081].
3. “Customer-built nodes/allowance/duration, unlimited/no-expiry composites, non-30-day paid launch presets, automatic renewal and standalone data/time add-ons are deferred.” [spec NG-02].
4. “Composite rows are routed to `composite/service.py` or refused; legacy code never claims, provisions or rewards them.” [tasks T052].
Full composite renewal is approved elsewhere; refusal here isolates the legacy product menu and engine rather than banning that workflow. Customer disable/resume remains T160/T165. No spec or production changes.

## Files
Create tests/integration/test_composite_telegram_toggle_renew_entry.py and review/T050kd-ke source/evidence files, this brief. Update tasks.md only at acceptance. Read-only production, installed skills, all existing tests and ancestor inventories.

## Interfaces and tests
Real router discovery invokes each callback, actual owned service selector and real synthetic SQLite. Marker projection in dict/sqlite is inherited, not composite-child persistence.
- test_composite_entry_before_any_effect: selected custom composite; toggle/full/volume/time; ValueError composite_unsupported before provider/products, Telegram publication, FSM and SQL.
- test_composite_pool_time_entry: config or associated-order discriminator; same pre-effect admission.
- test_legacy_toggle_exact_effects: both stored enable values, missing/legacy markers, dict/sqlite; exact server/user/new value → owner-scoped local write → history, retained sibling, refreshed card.
- test_legacy_renew_entry_exact_menu_or_state: missing/legacy dict/sqlite full/volume/time; exact callback product/target/mode or exact rate and waiting_amount state; unchanged SQL.
- test_unrelated_composite_selected_legacy: unrelated sibling does not prohibit selected legacy path.
- test_entry_ineligible_no_effect: disabled setting or absent owned selection; no business effects/FSM/SQL.
- test_toggle_remote_failure_preserves_local: synthetic PanelError preserves local state/history, no refresh.
External provider and subscription fetch are synthetic; accepted read downstream contracts are reused. No live protocol, durability, compensation or concurrency claim.

## How to check
Project .venv/bin/python with --network=deny. Target production collection: 51 cases, 37 pass + 14 exact DID NOT RAISE ValueError failures, assigned to missing T052/T053 dispatch. Exact IDs/reasons in review/T050kd-ke/expected_failures.json. Prior 4,493 accepted failures in review/T050kb-kc/offline-failures.json stay outside this packet.
Reference/mutations: .venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kd-ke/verify.py, mandatory verification_runner start --timeout 1800 --kill-grace 15 and own literal thread. Full offline: same runner around review/T050kd-ke/full.py; independently collected five-suite IDs, two disjoint file partitions, exact inherited/new failure and protected-source comparison.

## Out of scope
T051–T053 production guards, later positive composite workflows, payment protocol, unrelated fixes, test weakening, worktrees/pushes, batch67/68 orchestration.

## Open points
None.

---
## Reviewer verification
- Baseline: clean 9128535eaab950432f4e5409360b77736f3725c5; origin 0 behind/18 ahead, authorized branch 001-composite-subscriptions-impl and exact root verified. All unpublished history retained.
- Setup: prerequisite invoked through bash (file nonexecutable); requirements checklist 26/26; no extensions.yml/hooks or AGENTS.md found. Existing Python ignore patterns sufficient; plan source layout and task header read.
- Protected files: review/T050kd-ke/protected.json contains pre-edit tracked file hashes. Production unchanged.
- Source review: tasks T050–T053, spec FR-081/SC-012/NG-02/NG-07; FR-005/FR-014/NG-01 manual-payment exceptions preserved. Callback bodies inspected independently. Original #23 size/target/product/checkout reconciliation remains next packet work; not silently accepted here.
- Reference: variants.py injects minimal marker check into each independent callback, never substitutes either callback or selector. Full-renewal refusal protects legacy menu only. Source-only unique temporary copy, synthetic DB and explicit actual scratch --basetemp; no secrets/config/git/database copied. Dependencies are accepted source artifacts named in verify.py.

| Rule | Observation | Mutation |
| --- | --- | --- |
| T050/FR081 | Each actual entry refuses before effects | remove each guard; publish before each guard; remove custom/config/order predicate |
| FR081 compatibility | Legacy access remains allowed | overstrict each independent guard |
| Legacy toggle | Exact server/user/value/local owner/history | wrong remote user/value, wrong local owner, wrong history ID |
| Legacy renewal entry | Exact target/rate/full-plan callback mode | wrong target, rate, full-plan mode |

- Verification: pending reference plus 19 independent mutants; source transformations AST-validated. No invalid mutation counts accepted.
- Corrections: initial development fixture used uninstalled FSM/method names, then corrected to actual make_state/edit_product/get_custom_config_by_id. Setup enable write was initially observed as action; clear only setup log. Synthetic provider now implements refreshed get_user. Initial custom insertion already creates purchase history in addition to fixture history; compare pre-action count +1. These were short pre-campaign development checks, not accepted/excluded campaigns. Final production identity is 12 guard failures plus two full-menu isolation failures, no setup failures.
- Run routing: own actual thread mcp:launch:b20c182a0bf42d2d302cef21ac24b36d541f5723c2f13e111674c6bde5bba6e7; validated CLI preflight required. Reviewed existing quiet wrapper execs /home/nojan/.local/bin/t3 --log-level none preserving arguments. Supervisor never receives verification notifications.
- Cleanup/results/run manifests: pending; acceptance requires all reviewed evidence and source identity.
- Next: finish this packet, then reconcile #23 and #24 size before tests. BATCH66 maximum four normal units total; no fifth family.

## Delegation log
No child: all work sensitive owner-written tests/review tooling, no invented coder task.

Pending campaign: run `0ed2d7edf7054772b07fd186a3ce9b39`, absolute directory `/home/nojan/.local/state/shopvpn-verification/0ed2d7edf7054772b07fd186a3ce9b39`, log `check.log`; exact command `.venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kd-ke/verify.py`. Deadline 1800 seconds/grace 15. Manifest pins baseline revision/diff and test/variant/verifier hashes; review before reuse. No other runner or delegate active.

Final source review additions: #22 full-renewal menu independently iterates get_all_products and publishes svc_renew_pick controls. T050 composite-product isolation/FR081 requires omission before that legacy selection publication; #23 only guards the later checkout and does not observe this earlier direct effect. Two dict/sqlite menu cases retain the eligible legacy plan and exclude selected composite and wrong-panel products. Four legacy config time-renewal controls pin exact FSM. Foreign actor controls now use real alternate owner 5102 and actual selector, replacing a query-empty stand-in. This stays inside original #22, no family added/split. Initial entire campaign 0ed2d7edf7054772b07fd186a3ce9b39 is superseded with zero counts reused; original test/variant/verifier/evidence preserved. All its generated source identities were reconstructed, all relevant kills reviewed, source_changed=false; scratch absent and record acknowledged. Final reference/campaign repeats every case and mutant.

Pending replacement campaign: run `5f5434d7845448818b6594b392ce3c95`, directory `/home/nojan/.local/state/shopvpn-verification/5f5434d7845448818b6594b392ce3c95`, log check.log, exact command `.venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kd-ke/verify.py`, timeout1800/grace15. Manifest pins final tested identities; await notification, no polling.

Campaign 5f5434d7845448818b6594b392ce3c95 reviewed/acknowledged: 82 reference passes (51 packet +31 T029),19 valid independent relevant kills. All expected transforms reconstructed against pinned source and matched generated hashes; no invalid/surviving/unexecuted mutants. Every failed identity/reason reviewed; no setup failures. Source_changed=false, original scratch absent. Exact manifests/results/loghash/dispositions retained in run-inputs.json. Production 37pass+14 exact pending T052/T053. Await complete offline before acceptance/commit.

Pending full offline suite: `dca12b58448941d5889dd66362a4fadf`, `/home/nojan/.local/state/shopvpn-verification/dca12b58448941d5889dd66362a4fadf`, log check.log, command `.venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kd-ke/full.py`, deadline1800/grace15. Independent full collection, two disjoint file partitions constitute ONE complete suite. No source/test/tool edits until completion. Only local verification remains pending; no delegate or supervisor notification.

Acceptance: complete offline dca12b58448941d5889dd66362a4fadf reviewed/acknowledged,15152pass+4507exactdeclared/19659unique IDs,1102.258s;588characterization+53providerfactory pass. Full collection hash, disjoint partitions, exact reasons/protected hashes match; no errors/skips/regressions, source_changed=false. Logs/XML hashes and summary preserved; all scratch deleted. 82reference/19validkills accepted; initial campaign excluded/superseded entirely. All source/test/tool lines and JSON evidence reviewed; closing audit includes all124pins and preserved original tested inputs. No pending pair responsibilities. T050 remains unchecked; #23/#24 still assigned.
