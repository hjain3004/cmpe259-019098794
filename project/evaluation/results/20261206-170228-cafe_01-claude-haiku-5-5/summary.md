# Run 20261206-170228-cafe_01-claude-haiku-5-5

Model `claude-haiku-5-5`, prompt `answer_system_v2`, commit `eebf0f8`, scenario `cafe_01`, 21 conversations, 28 scored turns.

| Config | Turn success | Conversation success | Answer type | Exact values | Parsed | Median latency (s) | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C3 | 22/28 (79%) | 16/21 | 82% | 94% | 28/28 | 6.02 | 13206 |
| C6 | 21/28 (75%) | 16/21 | 79% | 89% | 28/28 | 5.73 | 13859 |

## Error rates

| Config | Unwarranted-warning rate | Over-abstention rate |
| --- | --- | --- |
| C3 | 0/21 (0%) | 0/18 (0%) |
| C6 | 0/21 (0%) | 0/18 (0%) |

## Grounding and usability

| Config | Mean recall | Mean precision | Mean citations | Median words | P90 words | Under 120 words |
| --- | --- | --- | --- | --- | --- | --- |
| C3 | 0.864 | 0.683 | 4.00 | 66 | 95 | 96% |
| C6 | 0.818 | 0.645 | 3.93 | 75 | 91 | 100% |

## Per-question-type turn success

| Label | C3 | C6 |
| --- | --- | --- |
| lookup | 4/4 | 4/4 |
| aggregation | 7/8 | 7/8 |
| temporal | 6/7 | 6/7 |
| linking | 7/10 | 6/10 |
| comparison | 6/7 | 6/7 |
| dialogue | 6/11 | 5/11 |
| abstention | 2/2 | 2/2 |

## Conversation success

| Conversation | C3 | C6 |
| --- | --- | --- |
| Q01 | pass | pass |
| Q02 | pass | pass |
| Q03 | pass | pass |
| Q04 | pass | pass |
| Q06 | pass | pass |
| Q07 | pass | pass |
| Q08 | pass | pass |
| Q09 | pass | pass |
| Q10 | pass | pass |
| Q11 | fail | fail |
| Q12 | pass | pass |
| Q13 | pass | pass |
| Q14 | pass | pass |
| Q15 | pass | pass |
| Q16 | pass | pass |
| Q17 | fail | fail |
| Q18 | fail | fail |
| Q19 | fail | fail |
| Q20 | fail | fail |
| Q29 | pass | pass |
| Q30 | pass | pass |

## Scoring Policy & Provenance

- Scorer version: `scorer_v3_1`
- Selected scoring policy: `strict_historical` (legacy default)
- Metadata & hashes: `metadata.json`
