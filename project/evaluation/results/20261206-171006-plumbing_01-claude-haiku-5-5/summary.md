# Run 20261206-171006-plumbing_01-claude-haiku-5-5

Model `claude-haiku-5-5`, prompt `answer_system_v2`, commit `eebf0f8`, scenario `plumbing_01`, 30 conversations, 40 scored turns.

| Config | Turn success | Conversation success | Answer type | Exact values | Parsed | Median latency (s) | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C3 | 30/40 (75%) | 23/30 | 78% | 86% | 38/40 | 5.56 | 11617 |
| C6 | 31/40 (78%) | 23/30 | 85% | 85% | 40/40 | 5.73 | 13318 |

## Error rates

| Config | Unwarranted-warning rate | Over-abstention rate |
| --- | --- | --- |
| C3 | 0/32 (0%) | 0/28 (0%) |
| C6 | 0/32 (0%) | 1/28 (4%) |

## Grounding and usability

| Config | Mean recall | Mean precision | Mean citations | Median words | P90 words | Under 120 words |
| --- | --- | --- | --- | --- | --- | --- |
| C3 | 0.818 | 0.685 | 3.61 | 55 | 108 | 95% |
| C6 | 0.873 | 0.696 | 4.05 | 65 | 97 | 98% |

## Per-question-type turn success

| Label | C3 | C6 |
| --- | --- | --- |
| lookup | 4/4 | 4/4 |
| aggregation | 8/11 | 8/11 |
| temporal | 7/10 | 10/10 |
| linking | 11/13 | 10/13 |
| comparison | 10/13 | 9/13 |
| dialogue | 8/16 | 11/16 |
| abstention | 2/2 | 1/2 |

## Conversation success

| Conversation | C3 | C6 |
| --- | --- | --- |
| Q01 | pass | pass |
| Q02 | pass | pass |
| Q03 | pass | pass |
| Q04 | pass | pass |
| Q05 | fail | pass |
| Q06 | pass | pass |
| Q07 | pass | pass |
| Q08 | pass | pass |
| Q09 | pass | pass |
| Q10 | pass | pass |
| Q11 | pass | pass |
| Q12 | pass | pass |
| Q13 | pass | fail |
| Q14 | pass | pass |
| Q15 | pass | pass |
| Q16 | pass | pass |
| Q17 | fail | fail |
| Q18 | fail | pass |
| Q19 | fail | pass |
| Q20 | fail | fail |
| Q21 | pass | pass |
| Q22 | fail | fail |
| Q23 | pass | pass |
| Q24 | pass | fail |
| Q25 | pass | pass |
| Q26 | pass | pass |
| Q27 | pass | pass |
| Q28 | fail | fail |
| Q29 | pass | pass |
| Q30 | pass | fail |

## Scoring Policy & Provenance

- Scorer version: `scorer_v3_1`
- Selected scoring policy: `strict_historical` (legacy default)
- Metadata & hashes: `metadata.json`
