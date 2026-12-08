# Retrieval Diagnosis (20261206-173127-landscaping_01-claude-haiku-5-5)

Source: `log.jsonl`.

## Overall mean recall@k and failure breakdown

| Config | Scored turns | Mean recall@k | Retrieval miss | Wrong reply type | Wrong value | Other |
| --- | --- | --- | --- | --- | --- | --- |
| C5 | 40 | 0.775 | 10 | 5 | 3 | 4 |

## Mean recall@k by question-type label

| Label | C5 |
| --- | --- |
| lookup | 0.875 (n=4) |
| aggregation | 0.867 (n=10) |
| temporal | 0.907 (n=9) |
| linking | 0.778 (n=12) |
| comparison | 0.636 (n=11) |
| dialogue | 0.773 (n=11) |
| abstention | 1.000 (n=1) |

## Retrieval misses by document type

| Config | Document type | Misses |
| --- | --- | --- |
| C5 | bank row | 5 |
| C5 | invoice | 6 |
| C5 | vendor record | 3 |

## Retrieval miss details

| Config | Query | Turn | Missed doc | Doc type | Turn text |
| --- | --- | --- | --- | --- | --- |
| C5 | Q01 | 0 | inv_RL-215 | invoice | What bills are due in the next seven days? |
| C5 | Q04 | 0 | txn_0514 | bank row | Did I already pay invoice MN-495? |
| C5 | Q07 | 0 | inv_IR-618 | invoice | Which bill should I verify before I pay it? |
| C5 | Q07 | 0 | vh_v_ironridge | vendor record | Which bill should I verify before I pay it? |
| C5 | Q10 | 0 | txn_0503 | bank row | Did I pay any invoice twice? |
| C5 | Q10 | 0 | txn_0506 | bank row | Did I pay any invoice twice? |
| C5 | Q21 | 1 | txn_0514 | bank row | Was the second invoice paid? |
| C5 | Q22 | 1 | inv_IR-618 | invoice | Compared with the previous invoice? |
| C5 | Q22 | 1 | inv_SUM-44 | invoice | Compared with the previous invoice? |
| C5 | Q22 | 2 | vh_v_ironridge | vendor record | Could it be a typo? |
| C5 | Q25 | 0 | txn_0516 | bank row | What remains due on PL-314 after the payment and credit? |
| C5 | Q27 | 0 | vh_v_meadow | vendor record | Show all invoices from Meadowlark after it changed its legal name. |
| C5 | Q28 | 0 | inv_BF-301 | invoice | What is my total outstanding? |
| C5 | Q28 | 0 | inv_IR-618 | invoice | What is my total outstanding? |

## Per-turn recall@k

| Config | Query | Turn | k | Recall@k | Success | Failure category |
| --- | --- | --- | --- | --- | --- | --- |
| C5 | Q01 | 0 | 8 | 0.50 | False | retrieval miss |
| C5 | Q02 | 0 | 8 | 1.00 | False | evidence retrieved, wrong value |
| C5 | Q03 | 0 | 8 | 1.00 | False | other |
| C5 | Q04 | 0 | 8 | 0.00 | False | retrieval miss |
| C5 | Q05 | 0 | 8 | 1.00 | True | - |
| C5 | Q06 | 0 | 8 | 1.00 | True | - |
| C5 | Q07 | 0 | 8 | 0.00 | False | retrieval miss |
| C5 | Q08 | 0 | 8 | 1.00 | True | - |
| C5 | Q09 | 0 | 8 | 1.00 | True | - |
| C5 | Q10 | 0 | 8 | 0.00 | False | retrieval miss |
| C5 | Q11 | 0 | 8 | 1.00 | True | - |
| C5 | Q12 | 0 | 8 | 1.00 | True | - |
| C5 | Q13 | 0 | 8 | 1.00 | True | - |
| C5 | Q14 | 0 | 8 | 1.00 | True | - |
| C5 | Q15 | 0 | 8 | 1.00 | True | - |
| C5 | Q16 | 0 | 8 | 1.00 | False | evidence retrieved, wrong reply type |
| C5 | Q17 | 0 | 8 | n/a | False | other |
| C5 | Q17 | 1 | 8 | 1.00 | False | evidence retrieved, wrong reply type |
| C5 | Q17 | 2 | 8 | 1.00 | False | evidence retrieved, wrong reply type |
| C5 | Q18 | 0 | 8 | n/a | True | - |
| C5 | Q18 | 1 | 8 | 1.00 | True | - |
| C5 | Q18 | 2 | 8 | 1.00 | True | - |
| C5 | Q19 | 0 | 8 | n/a | True | - |
| C5 | Q19 | 1 | 8 | 1.00 | False | evidence retrieved, wrong value |
| C5 | Q19 | 2 | 8 | 1.00 | True | - |
| C5 | Q20 | 0 | 8 | n/a | False | other |
| C5 | Q20 | 1 | 8 | 1.00 | True | - |
| C5 | Q21 | 1 | 8 | 0.50 | False | retrieval miss |
| C5 | Q21 | 2 | 8 | 1.00 | False | evidence retrieved, wrong reply type |
| C5 | Q22 | 0 | 8 | n/a | False | other |
| C5 | Q22 | 1 | 8 | 0.00 | False | retrieval miss |
| C5 | Q22 | 2 | 8 | 0.00 | False | retrieval miss |
| C5 | Q23 | 0 | 8 | 1.00 | False | evidence retrieved, wrong value |
| C5 | Q24 | 0 | 8 | 1.00 | True | - |
| C5 | Q25 | 0 | 8 | 0.67 | False | retrieval miss |
| C5 | Q26 | 0 | 8 | 1.00 | False | evidence retrieved, wrong reply type |
| C5 | Q27 | 0 | 8 | 0.67 | False | retrieval miss |
| C5 | Q28 | 0 | 8 | 0.00 | False | retrieval miss |
| C5 | Q29 | 0 | 8 | n/a | True | - |
| C5 | Q30 | 0 | 8 | 1.00 | True | - |

## Document-level retrieval at rank (QA lecture)

| Config | Turns | P@1 | P@3 | P@5 | P@8 | R@1 | R@3 | R@5 | R@8 | MRR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C5 | 34 | 0.353 | 0.304 | 0.247 | 0.180 | 0.287 | 0.554 | 0.667 | 0.775 | 0.537 |
