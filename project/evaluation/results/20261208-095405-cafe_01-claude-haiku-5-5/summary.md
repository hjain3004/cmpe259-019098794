# Run 20261208-095405-cafe_01-claude-haiku-5-5

Model `claude-haiku-5-5`, prompt `answer_system_v3`, commit `665f41b`, scenario `cafe_01`, 21 conversations, 28 scored turns.

| Config | Turn success | Conversation success | Answer type | Exact values | Parsed | Median latency (s) | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C7 | 24/28 (86%) | 17/21 | 93% | 97% | 28/28 | 5.14 | 12592 |

## Error rates

| Config | Unwarranted-warning rate | Over-abstention rate |
| --- | --- | --- |
| C7 | 1/21 (5%) | 0/18 (0%) |

## Grounding and usability

| Config | Mean recall | Mean precision | Mean citations | Median words | P90 words | Under 120 words |
| --- | --- | --- | --- | --- | --- | --- |
| C7 | 0.909 | 0.698 | 3.57 | 67 | 103 | 96% |

## Per-question-type turn success

| Label | C7 |
| --- | --- |
| lookup | 4/4 |
| aggregation | 7/8 |
| temporal | 6/7 |
| linking | 8/10 |
| comparison | 7/7 |
| dialogue | 8/11 |
| abstention | 2/2 |

## Conversation success

| Conversation | C7 |
| --- | --- |
| Q01 | pass |
| Q02 | pass |
| Q03 | pass |
| Q04 | pass |
| Q06 | pass |
| Q07 | pass |
| Q08 | pass |
| Q09 | pass |
| Q10 | pass |
| Q11 | fail |
| Q12 | pass |
| Q13 | pass |
| Q14 | pass |
| Q15 | pass |
| Q16 | pass |
| Q17 | fail |
| Q18 | pass |
| Q19 | fail |
| Q20 | fail |
| Q29 | pass |
| Q30 | pass |

## Scoring Policy & Provenance

- Scorer version: `scorer_v3_1`
- Selected scoring policy: `strict_historical` (legacy default)
- Metadata & hashes: `metadata.json`
