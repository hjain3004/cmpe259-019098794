# Run 20261208-100243-plumbing_01-claude-haiku-5-5

Model `claude-haiku-5-5`, prompt `answer_system_v3`, commit `665f41b`, scenario `plumbing_01`, 30 conversations, 40 scored turns.

| Config | Turn success | Conversation success | Answer type | Exact values | Parsed | Median latency (s) | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C3 | 29/40 (72%) | 22/30 | 78% | 89% | 39/40 | 5.27 | 12255 |
| C7 | 33/40 (82%) | 25/30 | 85% | 87% | 40/40 | 4.87 | 12574 |

## Error rates

| Config | Unwarranted-warning rate | Over-abstention rate |
| --- | --- | --- |
| C3 | 0/32 (0%) | 0/28 (0%) |
| C7 | 0/32 (0%) | 0/28 (0%) |

## Grounding and usability

| Config | Mean recall | Mean precision | Mean citations | Median words | P90 words | Under 120 words |
| --- | --- | --- | --- | --- | --- | --- |
| C3 | 0.823 | 0.655 | 3.87 | 61 | 106 | 95% |
| C7 | 0.853 | 0.687 | 3.55 | 56 | 97 | 100% |

## Per-question-type turn success

| Label | C3 | C7 |
| --- | --- | --- |
| lookup | 4/4 | 4/4 |
| aggregation | 10/11 | 9/11 |
| temporal | 10/10 | 9/10 |
| linking | 10/13 | 11/13 |
| comparison | 9/13 | 11/13 |
| dialogue | 8/16 | 10/16 |
| abstention | 2/2 | 2/2 |

## Conversation success

| Conversation | C3 | C7 |
| --- | --- | --- |
| Q01 | pass | pass |
| Q02 | pass | pass |
| Q03 | pass | pass |
| Q04 | pass | pass |
| Q05 | pass | pass |
| Q06 | pass | pass |
| Q07 | fail | pass |
| Q08 | pass | pass |
| Q09 | pass | pass |
| Q10 | pass | pass |
| Q11 | fail | pass |
| Q12 | pass | pass |
| Q13 | pass | pass |
| Q14 | pass | pass |
| Q15 | pass | pass |
| Q16 | pass | pass |
| Q17 | fail | fail |
| Q18 | fail | pass |
| Q19 | pass | fail |
| Q20 | fail | fail |
| Q21 | fail | pass |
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
