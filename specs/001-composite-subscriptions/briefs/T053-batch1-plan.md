# T053 batch 1 packet plan

Entry: `9eae988fc5a8c7e7203a6462352f86174cf523fb`. All 1,599 audited pure-T053 inherited failures have one exact packet owner in [packet-plan.json](review/T053-P01-P02/packet-plan.json), retaining original reasons, historical labels, concrete caller paths/functions and test-source hashes from the accepted T052 closure audit. No ID is ignored. Batch 1 delivers P01/P02; implementation continues in tasks.md order within each caller family, with one coder at a time in this checkout.

| Batch | Packet | Inherited failure IDs | Caller scope and carry-forwards |
| --- | --- | ---: | --- |
| 1 | T053-P01 | 13 | Mini App active catalog, selected tier/gateway ordinary product, ordinary checkout before auth and money. |
| 1 | T053-P02 | 38 | Mini App orders/custom lists, selected sub-info, eligible expiry, owned history. Finding4: bank own product mismatch + marked omitted direct order. |
| 2 | T053-P03 | 27 | Mini App trial catalog/claim and polymorphic test sources; custom purchase admission. |
| 2 | T053-P04 | 50 | Mini App mutation/renewal/transfer entry and reverse bank deletion. |
| 3 | T053-P05 | 18 | Signed Mini App custom and typed receipt delivery. Findings1–2: origin-only marking before auth/write/upload. |
| 3 | T053-P06 | 83 | All signed Mini App invoice/full-renewal admissions. Findings1–2: origin-only and NULL configs.order_id + same-owner reverse orders.config_id. |
| 4 | T053-P07 | 76 | Plisio callback and finalizer branches: auto/direct/stock/pool/custom-renewal/reseller/upstream. |
| 4 | T053-P08 | 52 | Aban callback and finalizer branches: auto/direct/stock/pool/custom-renewal/reseller. |
| 5 | T053-P09 | 52 | BluPal callback and finalizer branches: auto/direct/stock/pool/custom-renewal/reseller. |
| 5 | T053-P10 | 197 | Custom-gateway webhook/return/terminal/amount/complete and shared completion wrappers. |
| 6 | T053-P11 | 107 | Noapay/card/SMS callbacks, card status, provider multi-item and shared stock/settlement effects. Finding3: cross-user secondary reseller item and post-enumeration eligibility race through ordinary signed card-status check. Findings1–2 origin/reverse proof repeated at relevant providers. |
| 6 | T053-P12 | 29 | Web _build_reseller_self_config; Mini App reseller overview, generic/direct/custom reseller settlement/supply. |
| 7 | T053-P13 | 30 | Telegram custom selection/username/duration/volume/fixed checkout and inline stock; unsupported gift/add-on entry inventory. |
| 7 | T053-P14 | 80 | Telegram custom wallet/card/crypto/provider invoice and receipt continuations. |
| 8 | T053-P15 | 185 | Telegram service reads/mutations/auto-renewal/transfer/rename, remaining deletion entry guards. |
| 8 | T053-P16 | 211 | Telegram renewal target/parent resolution and checkout. |
| 9 | T053-P17 | 92 | Telegram renewal card/invoice/phone/receipt continuations. |
| 9 | T053-P18 | 48 | AI account/catalog/country/trial and stock retrieval/disclosure tools. |
| 10 | T053-P19 | 36 | AI wallet/purchase/confirmation dispatch. |
| 10 | T053-P20 | 175 | AI renewal/service/mutation dispatch and typed parent resolution; actual Telegram AI-dispatch handlers included. |

Findings1–2 are mandatory new test-first obligations in P05/P06 and every applicable callback in P07–P11: only originating purchase marked; older bank NULL-forward/same-owner reverse link; no first auth write, upload, invoice or payment effect. Finding3 lives in P11 and must drive the two T052 card-expiry cases through the ordinary Mini App status endpoint. Finding4 is P02's explicit bank-own-product refusal and omitted direct-provision order control.

This plan partitions inherited cases, not the full acceptance criteria. At each future packet, inventory all actual caller entry/continuation branches, including requirements with no inherited failing case (custom purchase, gifts, add-ons and final dispatch); add missing sensitive regressions before code, and keep their packet ownership in this plan. P03's polymorphic-source tests span several adapters and will be routed with shared read-only identification rather than duplicated classifiers. Large provider/parent matrices may be divided into named subpackets before briefing if reviewability requires it; do not duplicate a delegated or active packet. All future packets have the same xhigh Sol orchestrator/Hydrogen thought_level=xhigh routing because authority and side-effect ordering interact.

Reuse/extend composite/identification.py. Preserve 588/588 characterization, 53/53 provider-factory, native schemas without service_kind, exact allowed legacy paths and secret non-disclosure. Tests for money, usage, repeat safety, authority and secrets remain orchestrator-owned. Every accepted behavioral packet requires relevant real-code missing/late/over-strict mutations and complete final-tree eight-partition offline reconciliation (compatible packets may share one unchanged-tree run).

Keep T050/T051/T052 checked. T053 stays unchecked until every task criterion and Findings1–4 passes AND the complete suite has 0 total failures, 0 errors and 0 skips. The batch gate can pass with exact inherited outside-scope T053 failures; parent-task completion cannot. No worktrees, pushes, live services, skill/config edits or successor top-level threads.

Batch1 full execution result (mutation acceptance pending):57inherited IDs resolved:13P01+44P02. P02 includes6polymorphic test-source retrieval cases originally assigned to P03; they are within P02 customs/sub-info/history scope and are now removed from P03 remaining work (21of27 remain). Exact accepted/planned attribution is review/T053-P01-P02/resolution-attribution.json. Remaining total1,542; Findings1–3 remain in future packets, Finding4 is fully covered by P02.
