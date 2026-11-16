# Brief T050jl-jm: ordinary purchase and naming continuations
- **Status**: accepted
- **Tasks**: T050 only; Astra original #3 + #4, two normal families, final batch61 pair.
- **Packet type**: test-only
- **Orchestrator**: actual/recommended codex/gpt-6.1-sol/high (bounded caller isolation, no new authority/concurrency semantics).
- **Coder**: codex/gpt-6.1-sol/high requested/supported; no genuine nonsensitive remainder, no child fabricated.
- **Tests written by**: orchestrator; money, wallet, coupon, referral and FSM ordering.

## Goal
Actual cb_buy_start→_buy_start and random/manual naming continuation isolation before legacy effects. Preserve legacy checkout, partial/full wallet and actual fulfillment branch routing; no production changes or positive composite dispatch claim.

## What already exists
handlers_user.py cb_buy_start1034–1036/_buy_start1038–1253; random1256–1264; manual1267–1286. T01325characterization cases, T050fd/fe STOCK effects accepted. Family3 missing ordinary composite admission not closed by AI STOCK refusal. Family4 existing naming legacy controls do not establish composite admission. #3+#4 compatible shared checkout effects; no size split needed. No families already covered/discharged/replaced; no fifthfamily. PacketA #1+#2 accepted871f9ff; all unpublished history preserved, ROOT/currentbranch. No worktree/push.

## Rules
1. "Every legacy path listed in T051–T053 rejects a composite product, order or subscription with an explicit reason before any side effect, and the T013–T031 characterization suites still pass for legacy rows" [T050].
2. "Composite rows are routed to `composite/service.py` or refused; legacy code never claims, provisions or rewards them." [T052].
3. "Composite purchases/renewals create no purchase-based referral rewards, referring-reseller commissions, deferred payout promises or first-purchase referral consumption." [NG-05].
4. "Purchase for another recipient, customer/owner reassignment to another account, personal checkout names and later bot-label/remote-email renaming are deferred." [NG-06].
FR-081/SC-012 preserve supported legacy behavior; owner ledger requires admission, not blanket main-store payment prohibition. FR005/NG01 manual-payment exceptions, unrelated topups and invite-only rewards retained. T051–T053 production/T211–T214 positive receipt/live gates outside scope.

## Files
Create tests/integration/test_composite_purchase_naming_continuations.py; review/T050jl-jm/*; brief. Only tasks acceptance annotation later. Production, specs, skills, inherited tests/evidence read-only.

## Interfaces and Tests
60cases=10scenarios×missing/legacy/composite×dict/sqlite. 10scenarios: buy STOCK/DIRECT/AUTO×partial/full wallet; random/manual DIRECT×partial/full. Price100000/quantity2/coupon10000/wallet30000or250000; fullused190000,partialused30000/remainder160000; referral10percent of base200000→20000. Manualname shop-valid_name, randomNone. DIRECT buy prompts naming before money; random/manual actual completion select DIRECT. AUTO selects pool; STOCK actual allocation/approval retained. Provision transport stand-in only, exact dbidentity/product/quantity/owner/order and branch. Real SQL/asyncio.to_thread/notification/delivery functions. Fake Telegram/FSM and synthetic product marker projection only. Other product has unique links/unrelatedcomposite marker; whole DB/state unchanged on composite refusal. No actual HTTP/dispatch-filter authority claim.
Composite explicit ValueError('composite_unsupported') before stock/naming/wallet/coupon/order/provision/allocation/rewards/messages/state. Manual prefix/username reads tracked independently. Legacy exact order fields/coupon usage/wallet/referrer/state/name/financial effect ordering and actual remote branch tuple. T013 broader quantity, invalid-name, fault/crash controls reused; accepted STOCK matrix not recreated. Added positive STOCK caller control uses selected coupon+quantity2 at required admission boundary, not a new STOCK alert campaign.

## How to check
.venv/bin/python -m pytest tests/integration/test_composite_purchase_naming_continuations.py --network=deny -q
Expected40productionpass+20exactmissingT052/T053 (DID NOT RAISE ValueError), IDs/reasons expected_failures.json. Prior4247 accepted failures T050jj-jk/offline-failures.json. Reference+25T013, mutations, full offline with exact comparison. No errors/skips accepted.

## Open points
None.

## Reviewer verification
Source requirements independently re-read T050–T053, FR081/SC012/NG05/06, source exact functions, T013 fixtures and accepted inlineSTOCK evidence. Same session preflight/checklist26/26/no extension hooks; no prerequisite/product blocker.
Reference variants.py inserts shared _buy_start guard before stock and independent manual guard before prefix/username effects. Random caller has no prior effect beyond state read; shared _buy_start guard is sufficient there, actual random caller still invoked. No redundant masked random guard added. Guard removals/overstrict guards, wallet amount/order financial values/owner/name/quantity, coupon consumption, debit-before-coupon order, pending/name state, full clear/approval/reward base/provider branch and callback arguments independently mutated. Source-only unique scratch; all DB+pytest temporary under actual scratch/pytest-state. Artifacts verify.py,variants.py,evidence.json,compare.py,offline.py,expected_failures.json,protected.json,inventory-pins.json,run-inputs.json,closing_audit.py. Imported source helper from ../T050jj-jk/variants.py pinned as dependency. Each generated source hash reconstructed at review. Overstrict ValueError accepted only exact expected class/message and legacy positive packet-test identity; no syntax/setup/timeouts count as kills.
60tests are sensitive owner-written, no genuine nonsensitive remainder. No delegate launched, settings support verified earlier this thread. Unique scratch copied Python source only, no credentials/databases/git. Full offline once for this combined packet. Deadline1800+15grace, mandatory own-thread CLIpreflight with reviewed exact t3 quiet wrapper.
Development setup issues corrected before recorded campaign: sibling duplicate-link fixture corrected to unique synthetic links; nested referral wallet-credit trace included; ambiguous mutation anchors narrowed by preflight. These are excluded development attempts, not campaigns or accepted failure evidence. No requirement weakened.
Protected baseline initial871f9ff;115ancestor inventory pins (including packetA) unchanged. Precise source-to-test bounds above, no exhaustive crossproducts claimed. Existing nontransactional debit/coupon/order and later failure behavior retained under T013; no durability/compensation/reconciliation/concurrency/authority closure.
Verification pending. Own literal notification thread mcp:launch:2b6728e0e2cdf5be59172fa06577eb8b9d977ee9fabef643162f980c139d1cef. Run metadata appended below. Only review artifacts after launches; preserve tested source/tests/tools.

## Delegation log
Direct owner work. No child; no nonsensitive remainder.

Campaign e241e61a62234bbdb757d8bc234fa976 pending; absolute directory /home/nojan/.local/state/shopvpn-verification/e241e61a62234bbdb757d8bc234fa976. Exact command/deadline1800/grace15/log/revision/diff/artifact hashes in run-inputs.json.

Campaign reviewed85reference executions(60new+25T013),23validindependentmutationkills. Exact IDs/reasons relevant to each intended rule inspected; no survivors/invalid/excludedcampaigns. Source/test/tool/dependency/generatedmutant identities reconstructed;source_changed=false. Unique scratchdeleted. No changes to testedinputs.

Offline71169d9320634189983e5d1bfde4c0b7 pending; absolute run directory /home/nojan/.local/state/shopvpn-verification/71169d9320634189983e5d1bfde4c0b7. Exact command/revision/diff/artifacthashes/log/deadline1800/grace15 in run-inputs.json. Source/tests/tools preserved.

Offline accepted14739pass+4267exactdeclared/19006total;588characterization+53factory pass. No errors/skips/regressions; exact independent IDs/stable reasons and protected hashes matched.1574.599seconds;source_changed=false. Both runner records reviewed/acknowledged. Source/test/tool identities preserved. Only review/brief/tasks acceptance artifacts changed afterward.

Final review: all new source/test/tool lines reviewed; no network/secrets/newskips/xfails/loosened characterization/production edits. Generated JSON/pins/failure maps parsed and checked mechanically. Requirement-to-case-to-mutation mapping recorded in finite matrix above and evidence.json. Both closing audits pass, all115ancestor pins retained. Final remaining.md accounts original36−4=32, original9/10/11forecast and after61 8/9/10plusclosure. Four accepted runner records, no campaign exclusions or pending responsibilities. closing-audit.json records exact reviewed identities and dispositions. Pre/post hook file absent. No delegate/request/backgroundcheck remains. Batch61 complete once committed/reported;STOP/no62.
