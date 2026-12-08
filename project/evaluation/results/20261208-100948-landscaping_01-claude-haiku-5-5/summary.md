# Run 20261208-100948-landscaping_01-claude-haiku-5-5

Model `claude-haiku-5-5`, prompt `answer_system_v3`, commit `665f41b`, scenario `landscaping_01`, 30 conversations, 40 scored turns.

| Config | Turn success | Conversation success | Answer type | Exact values | Parsed | Median latency (s) | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C3 | 26/40 (65%) | 19/30 | 80% | 78% | 39/40 | 5.68 | 11751 |
| C7 | 29/40 (72%) | 22/30 | 82% | 82% | 38/40 | 5.3 | 12325 |

## Error rates

| Config | Unwarranted-warning rate | Over-abstention rate |
| --- | --- | --- |
| C3 | 0/32 (0%) | 0/28 (0%) |
| C7 | 0/32 (0%) | 0/28 (0%) |

## Grounding and usability

| Config | Mean recall | Mean precision | Mean citations | Median words | P90 words | Under 120 words |
| --- | --- | --- | --- | --- | --- | --- |
| C3 | 0.778 | 0.580 | 3.36 | 68 | 110 | 92% |
| C7 | 0.838 | 0.625 | 3.47 | 71 | 92 | 100% |

## Per-question-type turn success

| Label | C3 | C7 |
| --- | --- | --- |
| lookup | 2/4 | 3/4 |
| aggregation | 7/11 | 7/11 |
| temporal | 6/10 | 7/10 |
| linking | 10/13 | 10/13 |
| comparison | 9/13 | 11/13 |
| dialogue | 8/16 | 9/16 |
| abstention | 2/2 | 2/2 |

## Conversation success

| Conversation | C3 | C7 |
| --- | --- | --- |
| Q01 | fail | fail |
| Q02 | fail | pass |
| Q03 | fail | pass |
| Q04 | pass | pass |
| Q05 | pass | pass |
| Q06 | pass | pass |
| Q07 | pass | pass |
| Q08 | pass | pass |
| Q09 | pass | pass |
| Q10 | pass | pass |
| Q11 | fail | fail |
| Q12 | pass | pass |
| Q13 | fail | pass |
| Q14 | pass | pass |
| Q15 | pass | fail |
| Q16 | pass | pass |
| Q17 | fail | fail |
| Q18 | fail | pass |
| Q19 | fail | fail |
| Q20 | fail | fail |
| Q21 | pass | pass |
| Q22 | fail | fail |
| Q23 | pass | pass |
| Q24 | pass | pass |
| Q25 | pass | pass |
| Q26 | pass | pass |
| Q27 | pass | pass |
| Q28 | fail | fail |
| Q29 | pass | pass |
| Q30 | pass | pass |

## Scoring Policy & Provenance

- Scorer version: `scorer_v3_1`
- Selected scoring policy: `strict_historical` (legacy default)
- Metadata & hashes: `metadata.json`
