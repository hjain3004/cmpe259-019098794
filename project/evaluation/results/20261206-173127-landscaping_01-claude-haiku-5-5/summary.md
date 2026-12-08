# Run 20261206-173127-landscaping_01-claude-haiku-5-5

Model `claude-haiku-5-5`, prompt `answer_system_v2`, commit `eebf0f8`, scenario `landscaping_01`, 30 conversations, 40 scored turns.

| Config | Turn success | Conversation success | Answer type | Exact values | Parsed | Median latency (s) | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C5 | 18/40 (45%) | 13/30 | 60% | 75% | 40/40 | 6.31 | 5230 |

## Error rates

| Config | Unwarranted-warning rate | Over-abstention rate |
| --- | --- | --- |
| C5 | 2/32 (6%) | 7/28 (25%) |

## Grounding and usability

| Config | Mean recall | Mean precision | Mean citations | Median words | P90 words | Under 120 words |
| --- | --- | --- | --- | --- | --- | --- |
| C5 | 0.672 | 0.477 | 3.48 | 86 | 116 | 90% |

## Per-question-type turn success

| Label | C5 |
| --- | --- |
| lookup | 1/4 |
| aggregation | 7/11 |
| temporal | 4/10 |
| linking | 4/13 |
| comparison | 6/13 |
| dialogue | 6/16 |
| abstention | 2/2 |

## Conversation success

| Conversation | C5 |
| --- | --- |
| Q01 | fail |
| Q02 | fail |
| Q03 | fail |
| Q04 | fail |
| Q05 | pass |
| Q06 | pass |
| Q07 | fail |
| Q08 | pass |
| Q09 | pass |
| Q10 | fail |
| Q11 | pass |
| Q12 | pass |
| Q13 | pass |
| Q14 | pass |
| Q15 | pass |
| Q16 | fail |
| Q17 | fail |
| Q18 | pass |
| Q19 | fail |
| Q20 | fail |
| Q21 | fail |
| Q22 | fail |
| Q23 | fail |
| Q24 | pass |
| Q25 | fail |
| Q26 | fail |
| Q27 | fail |
| Q28 | fail |
| Q29 | pass |
| Q30 | pass |

## Scoring Policy & Provenance

- Scorer version: `scorer_v3_1`
- Selected scoring policy: `strict_historical` (legacy default)
- Metadata & hashes: `metadata.json`
