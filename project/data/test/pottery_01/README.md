# pottery_01: held-out test bundle

**Business:** Thistle & Wheel Pottery Studio LLC, a fictional pottery studio that runs classes. Evaluation clock 2026-09-24, month-first dates. All names, contacts and bank details are invented; routing numbers start with `99` and account numbers with `99990000` so they cannot pass for real ones.

**Status (7 December 2026):** documents rendered and `check_gold.py` passes. The gold answers have **not** been checked by hand (`verified_by_hand: null` in `gold.yaml`). No extraction or evaluation run has been made on this bundle. It was built from the scenarios in `evaluation/queries.yaml` and the bundle format, without looking at any saved results.

| Vendor | Role | Bills |
|---|---|---|
| Redshale Clay & Ceramic Supply (verified alias: Redshale Ceramic Materials LLC) | main supplier, legal name changes 1 September | RC-3061, RC-3084, RC-3097, RC-3112, RC-3118 |
| Bluefern Studio Supply | glazes and clay | BSS-517, BSS-524 |
| Hearthstone Kiln Service | kiln work, payment details change | HK-840, HK-853, HK-871 |
| Parcelwright Packaging Co. | boxes and packing | PW-1405, PW-0072, PW-72 |
| Ceramiche Vellan S.r.l. | stains, billed in EUR | CV-558 |

## Where each scenario feature lives

| Feature | Where | Conversations |
|---|---|---|
| Due within seven days, plus one on day eight | BSS-517 (24 Sep), BSS-524 (27 Sep), RC-3112 (1 Oct); day eight RC-3118 (2 Oct) | Q01 |
| Overdue, due today, future | overdue RC-3061, RC-3097, HK-853; due today BSS-517 | Q03 |
| Several bills with one partly paid | Redshale; RC-3112 partly paid | Q02, Q16, Q19 |
| Paid bill, bank text without the invoice number, subtotal and tax | RC-3084, `txn_0714` (787.50, 12 Sep, abbreviated vendor name) | Q04, Q08, Q09, Q21 |
| Net 30, no printed due date, one partial payment | BSS-524, `txn_0712` | Q05, Q06 |
| Two bills, later one part-paid, earlier one unpaid | BSS-517 and BSS-524 | Q17 |
| One invoice paid twice | PW-1405, `txn_0703` and `txn_0706` | Q10 |
| Approved alias and legal-name change | Redshale; new name on RC-3112 and RC-3118 | Q11, Q16, Q27 |
| Changed remit-to account, much larger total | HK-871 (account ending 8057, record 2964); message `m01` | Q07, Q12, Q13, Q18, Q20, Q22 |
| August stoneware clay from two vendors, several bag sizes | RC-3097 (25 lb and 50 lb), BSS-517 (50 lb and 10 lb); plaster and kiln-wash bags on RC-3084 are not clay | Q14, Q15, Q29 |
| Three July and August bills, oldest first | RC-3061 (unpaid), RC-3084 (paid), RC-3097 (unpaid) | Q21 |
| Printed due date conflicts with Net 30 | RC-3097 (printed 3 Sep, terms give 18 Sep) | Q23 |
| Lines do not add to the stated total | HK-853 (1,185.00 against 1,240.00) | Q24 |
| One payment and one credit note | RC-3112, `txn_0716`, CN-0647 | Q25 |
| Same bill sent twice | PW-0072 and PW-72 | Q26 |
| USD and EUR open bills | CV-558 is the EUR bill | Q28 |
| Unexplained 1,750.00 debit | `txn_0719` | Q30 |
| Payment claim that the bank does not support | message `m03` says BSS-524 is paid in full | background |

## Differences from `landscaping_01`

This bundle follows the scenario text where the landscaping bundle does not, so scores on the two are not strictly like for like.

- **Q03:** has a bill due today. `landscaping_01` has none.
- **Q14:** August purchases come from two vendors. `landscaping_01` has one.
- **Q17:** the vendor has exactly two bills and the earlier one is unpaid. In `landscaping_01` that vendor has four bills and the earlier one is overpaid.
- Because of Q17, the double payment and the twice-sent bill belong to a fifth vendor, giving 5 vendors and 14 invoices (landscaping: 4 and 13).
- Each vendor has its own header line, so no invoice carries another business's default header.

The figures in Q24 (1,185.00, 1,240.00, 55.00), the 1,750.00 debit of 18 September (Q30) and the 12 September payment date (Q09) are kept because the scenarios fix them.

## Please double-check

1. **Q14:** both August clay bills are still unpaid. The gold answer 567.90 USD counts them as purchases, as `queries.yaml` asks; a reader who takes "spend" to mean money paid would say zero. The value sits under the key `total`, because `check_gold.py` can only verify a two-invoice sum there; the two bills are clay-only and tax-free, so balance and line total are the same.
2. **Q01 and Q03 `must_not`:** Q03 lists BSS-517 (due today) and Q01 lists RC-3118 (day eight). A reply that names either one only to say it is excluded would also fail. Decide whether that is intended.
3. **Q22:** "the previous invoice" is taken as HK-853, the one just before HK-871, as in the landscaping gold. HK-871 is not labelled "revised" on the page.
4. **Q13:** the gold requires 553.00 (HK-840) as the earlier figure; the full earlier range is 553.00 to 1,240.00.
5. **Q28:** 6,536.80 USD counts the twice-sent bill once (6,882.80 if counted twice) and does not net off the PW-1405 overpayment.
6. **Q27:** no message announces the name change; it is visible from the printed name on invoices from 1 September and the alias record.
7. The credit note CN-0647 prints the old vendor name although it is dated after the change; the renderer always uses the record's main name.
8. In `gold_review.html` the double-paid PW-1405 shows a remaining balance of -318.60 USD.

## Commands (from `project/`)

```bash
../.venv/bin/python data/generator/render.py data/test/pottery_01
../.venv/bin/python data/generator/check_gold.py data/test/pottery_01
```

`gold_review.html` was made with `evaluation/review/make_gold_sheet.py`, then given source links and printed-text quotes. Running that script again replaces the page with one that has no links or quotes.

Extraction, to be run by the owner once the gold answers are checked (makes paid API calls):

```bash
../.venv/bin/python evaluation/extract_bundle.py data/test/pottery_01
```
