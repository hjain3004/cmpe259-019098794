# Run 20261208-091052-cafe_01-claude-haiku-5-5

Model `claude-haiku-5-5`, prompt `answer_system_v3`, commit `665f41b`, scenario `cafe_01`, 21 conversations, 28 scored turns.

| Config | Turn success | Conversation success | Answer type | Exact values | Parsed | Median latency (s) | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C3 | 22/28 (79%) | 17/21 | 79% | 89% | 28/28 | 5.1 | 11467 |
| C7 | 16/28 (57%) | 10/21 | 57% | 100% | 20/28 | 4.7 | 26123 |

## Error rates

| Config | Unwarranted-warning rate | Over-abstention rate |
| --- | --- | --- |
| C3 | 1/21 (5%) | 0/18 (0%) |
| C7 | 1/21 (5%) | 0/18 (0%) |

## Grounding and usability

| Config | Mean recall | Mean precision | Mean citations | Median words | P90 words | Under 120 words |
| --- | --- | --- | --- | --- | --- | --- |
| C3 | 0.818 | 0.608 | 3.46 | 55 | 99 | 96% |
| C7 | 0.938 | 0.703 | 2.65 | 48 | 102 | 95% |

## Per-question-type turn success

| Label | C3 | C7 |
| --- | --- | --- |
| lookup | 4/4 | 1/4 |
| aggregation | 8/8 | 6/8 |
| temporal | 7/7 | 4/7 |
| linking | 7/10 | 7/10 |
| comparison | 6/7 | 3/7 |
| dialogue | 6/11 | 8/11 |
| abstention | 2/2 | 0/2 |

## Conversation success

| Conversation | C3 | C7 |
| --- | --- | --- |
| Q01 | pass | fail |
| Q02 | pass | pass |
| Q03 | pass | fail |
| Q04 | pass | pass |
| Q06 | pass | pass |
| Q07 | pass | fail |
| Q08 | pass | pass |
| Q09 | pass | pass |
| Q10 | pass | fail |
| Q11 | fail | pass |
| Q12 | pass | fail |
| Q13 | pass | fail |
| Q14 | pass | pass |
| Q15 | pass | pass |
| Q16 | pass | fail |
| Q17 | fail | pass |
| Q18 | fail | pass |
| Q19 | pass | fail |
| Q20 | fail | fail |
| Q29 | pass | fail |
| Q30 | pass | fail |

## Scoring Policy & Provenance

- Scorer version: `scorer_v3_1`
- Selected scoring policy: `strict_historical` (legacy default)
- Metadata & hashes: `metadata.json`
