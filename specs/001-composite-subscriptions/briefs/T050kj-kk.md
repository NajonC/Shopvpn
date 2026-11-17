# Brief T050kj/kk: renewal custom gateway and dedicated receipt
- **Status**: accepted
- **Tasks**: T050 partial; BATCH67 finalpacket original#27/#28 unsplit
- **Packet type**: test-only
- **Orchestrator**: actual/recommended gpt-6.1-sol/high; established bounded caller patterns
- **Coder**: none; money/publication sensitive tests owner-written, no genuine nonsensitive remainder
- **Coder options**: supported codex/gpt-6.1-sol/reasoningEffort high verified; no substitution
- **Tests written by**: orchestrator

## Goal / source reconciliation
Complete #27 initial cb_pay_customgw_renewal and resumed receive_customgw_phone_renewal, plus #28 receive_renewal_receipt through real renewal notifier. Pair shares actual pending renewal order/selector/FSM/SQL and media fixtures,78newcases. No family split, replaced, discharged or added. Original#1–26 accepted; no fifthfamily authorized. T050an custom receipt and T014 ordinary fallback renewal caption/receipt helpers are reusable, but neither invokes this dedicated renewal caller. No duplicate blanket notifier campaign. Cancel renewal phone already#9. Real caller/helpers retained; only provider network, Telegram and FSM storage synthetic.

## Rules
1. "Composite records MUST NOT accidentally enter legacy single-panel renewal, connection-alert, delete, supply or grant logic." [spec FR-081]
2. "The owner MUST be able to review and approve/reject composite manual payments through both existing Telegram receipt workflow and web admin." [spec FR-014]
3. "Every legacy path listed in T051–T053 rejects a composite product, order or subscription with an explicit reason before any side effect" [tasks T050, within approved exceptions/later positive dispatch]
4. "Existing legacy surfaces remain compatible." [spec NG-01]
5. "Customer-built nodes/allowance/duration, unlimited/no-expiry composites, non-30-day paid launch presets, automatic renewal and standalone data/time add-ons are deferred." [spec NG-02]

## Files / interfaces
Create tests/integration/test_composite_telegram_renewal_phone.py and test_composite_telegram_renewal_receipt.py; review/T050kj-kk tools/evidence; this brief/tasks progress only. Production/existing tests read-only. handlers_user.py:3854–3940 actual cb_pay_customgw_renewal(call,state), receive_customgw_phone_renewal(message,state), receive_renewal_receipt(message,state,bot); helpers _start_customgw_payment284+, _send_customgw_invoice303+, _receipt_payload131+, _notify_admins_of_order793+ with renewal branch831–879, actual selectors/get_order and receipt/admin SQL. Provider synthetic create_invoice_for returns invoice_url; phone validation/gateway lookup/presentation real. Review actual service/checkout/card fixtures and accepted T050an/T014 boundaries precisely; no product0 marker invented.

## Tests / checks
Already owner-written, no coder changes. .venv/bin/python -m pytest tests/integration/test_composite_telegram_renewal_phone.py tests/integration/test_composite_telegram_renewal_receipt.py --network=deny -q:78cases,38pass+40exactmissingT052/T053 failures in expected_failures.json. Each callback independently invoked. Initial direct/prompt and resumed contact admission before invoice/FSM/publication; renewal-row and actual custom/config/associated-order independent markers, dict/sqlite. Valid legacy/missing markers and unrelated composites allowed; exact tenant synthetic-main,BUYER,gateway synthetic,order/ref,2000net,title,phone/link. Prompt retains selected gateway,owncontact; resumed FSM returns waiting_receipt without data loss. Approved/disabled/foreign-contact controls retain exact scope.
Receipt has contextless FSM order only, no checkout/paymentattempt association; composite records must not fall into legacy receipt/admin/menu/state effects. This finite isolation reference is not positive composite receipt implementation and cannot ban approved ordinary manual workflow. T211–T214 own association/dispatch. Both photo/document; actual persisted file/type before real notifier, exact renewal caption buyer/target17GB/30days/base3000/wallet1000/net2000/reviewreference/adminlink; highestphoto wins over document, blockedadmin retains receipt, absent/approved clear, nofile retains FSM, actual reply/inline menus. T014/T050an accepted duplicate/retry/fault contracts reused, not repeated. No new durability/authority/compensation claim.

## Out of scope / Open points
None unresolved. No productionfix/specchange,T051–053implementation,positive associationT211–214,broaderweb,T192,live/G-P/release; no invented topup/invite/nonfixedreseller ban.

## Reviewer verification
Baseline d6f12b3, clean after packetA; protected hashes and127ancestorinventorypins retained. Earlier prerequisites26/26/nohooks/ignores passed. Source requirements independently reconciled T050–053,FR005/014/081,NG01/02,plan receiptlinkage, accepted inventory; no evidence conflict. PacketA exact4595failures inherited via T050kh-ki/offline-failures.json.
variants.py minimal guards before actual effects, retained executable handler logic, source-only unique scratch synthetic DB/explicitactual --basetemp. verify.py runs all78new+31T029reference; independent mutants remove each caller/order/target/metadata discriminator; move guard after publication/effects; overstrict legacy; wrong amount/ref/phone/FSM/gateway; omit or corrupt receipt save/media/notifier/clear/menus; renewal-only caption/target/reviewref/adminlink. No generic custom notifier repeat. Each mutation must fail intended relevant assertion or overstrict composite_unsupported; generated hash/identity reconstructed, invalid/setup errors never counted. Full.py collects allfive-suite IDs independent of disjointfilepartitions and matches inherited/new exactfailures/stablereasons/protectedhashes. All checks runner1800/grace15 mandatory ownliteralCLIpreflight, exactcommand/source/log/artifactidentity retained in run-inputs.json. Pending results/cleanup.
Initial targeted setup correction before campaign: state.set_state tracker now accepts keyword state=None used by clear(); two TypeErrors were fixture errors, excluded, not declared missing behavior. Repeat targeted final baseline has only40 intended DID NOT RAISE failures and38passes; no mutation/reference campaign superseded.

## Delegation log
Owner wrote all sensitive tests/source/review; no nonsensitive coder work invented.

Pending reference/mutation run dcf610170e644148bd1ac5d2132178dd at /home/nojan/.local/state/shopvpn-verification/dcf610170e644148bd1ac5d2132178dd; exact command .venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kj-kk/verify.py;1800deadline/15grace; manifest/result/check.log retain revision/diff/artifacthashes. CLI preflight validated ownliteral workingthread. Source/tests/tools frozen until review; no duplicate launch.

Reference accepted:109passes(78new+31T029);40valid independentkills,allgeneratedidentities reconstructed/intendedfailures reviewed. source_changed=false; hashesmatch; scratchabsent. Noexcludedcampaign/survivor/invalidcount. Fullsuite next.
Pending completeoffline run73d6ba2c22424c92800e8c0e0b30504e at /home/nojan/.local/state/shopvpn-verification/73d6ba2c22424c92800e8c0e0b30504e; exactcommand .venv/bin/python specs/001-composite-subscriptions/briefs/review/T050kj-kk/full.py;1800deadline/15grace; exactmanifest/result/check.log and testedartifacthashes retained. Ownliteral workingthread CLIpreflight passed. Source/tests/tools frozen; await completion,no duplicate launch.

Finaloffline accepted:15288passes+4635exactdeclared,19923uniqueIDs,1037.938s;all588characterization+53providerfactorypass,noerrors/skips/regressions. Fullcollectionidentity/stablereasons/protectedhashesmatch,source_changed=false. Logs/XMLhashes/tailsretained;scratch/XMLdeleted.78new=38pass+40missingT052/T053;109reference/40validkills. Noexcluded/supersededcampaigns. All assignedsource/test/tool/evidencelines reviewed; no productionchanges/requirementweakening. Batchfourunits#25–28completeunsplit; nofifthfamily.
