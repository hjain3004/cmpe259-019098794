# Run 20261206-174642-landscaping_01-claude-haiku-5-5

Model `claude-haiku-5-5`, prompt `answer_system_v2`, commit `eebf0f8`, scenario `landscaping_01`, 30 conversations, 40 scored turns.

| Config | Turn success | Conversation success | Answer type | Exact values | Parsed | Median latency (s) | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C0 | 25/40 (62%) | 18/30 | 78% | 84% | 40/40 | 6.71 | 9492 |
| C1 | 15/40 (38%) | 11/30 | 62% | 67% | 39/40 | 5.77 | 5113 |
| C2 | 19/40 (48%) | 13/30 | 65% | 69% | 40/40 | 5.74 | 4919 |
| C3 | 28/40 (70%) | 20/30 | 82% | 78% | 40/40 | 5.32 | 11910 |
| C4 | 26/40 (65%) | 19/30 | 80% | 78% | 39/40 | 5.02 | 12476 |

## Error rates

| Config | Unwarranted-warning rate | Over-abstention rate |
| --- | --- | --- |
| C0 | 0/32 (0%) | 0/28 (0%) |
| C1 | 2/32 (6%) | 6/28 (21%) |
| C2 | 2/32 (6%) | 7/28 (25%) |
| C3 | 0/32 (0%) | 2/28 (7%) |
| C4 | 0/32 (0%) | 2/28 (7%) |

## Grounding and usability

| Config | Mean recall | Mean precision | Mean citations | Median words | P90 words | Under 120 words |
| --- | --- | --- | --- | --- | --- | --- |
| C0 | 0.971 | 0.495 | 4.58 | 83 | 115 | 92% |
| C1 | 0.586 | 0.431 | 3.36 | 87 | 136 | 87% |
| C2 | 0.637 | 0.440 | 3.52 | 85 | 116 | 92% |
| C3 | 0.784 | 0.584 | 3.52 | 75 | 96 | 95% |
| C4 | 0.784 | 0.563 | 3.69 | 71 | 111 | 95% |

## Per-question-type turn success

| Label | C0 | C1 | C2 | C3 | C4 |
| --- | --- | --- | --- | --- | --- |
| lookup | 3/4 | 1/4 | 2/4 | 3/4 | 2/4 |
| aggregation | 6/11 | 3/11 | 5/11 | 6/11 | 5/11 |
| temporal | 4/10 | 1/10 | 4/10 | 6/10 | 4/10 |
| linking | 9/13 | 5/13 | 7/13 | 10/13 | 10/13 |
| comparison | 10/13 | 6/13 | 7/13 | 11/13 | 11/13 |
| dialogue | 8/16 | 4/16 | 6/16 | 10/16 | 9/16 |
| abstention | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |

## Conversation success

| Conversation | C0 | C1 | C2 | C3 | C4 |
| --- | --- | --- | --- | --- | --- |
| Q01 | fail | fail | fail | fail | fail |
| Q02 | fail | fail | fail | fail | fail |
| Q03 | pass | fail | fail | pass | fail |
| Q04 | pass | fail | fail | pass | pass |
| Q05 | pass | pass | pass | pass | pass |
| Q06 | pass | pass | pass | pass | pass |
| Q07 | pass | fail | fail | pass | pass |
| Q08 | pass | pass | pass | pass | pass |
| Q09 | pass | pass | pass | pass | pass |
| Q10 | pass | fail | fail | pass | pass |
| Q11 | pass | pass | pass | fail | fail |
| Q12 | pass | pass | pass | pass | pass |
| Q13 | pass | fail | fail | pass | pass |
| Q14 | fail | fail | fail | fail | fail |
| Q15 | pass | pass | pass | fail | fail |
| Q16 | pass | fail | pass | pass | pass |
| Q17 | fail | fail | fail | fail | fail |
| Q18 | pass | fail | fail | pass | pass |
| Q19 | fail | fail | fail | fail | fail |
| Q20 | fail | fail | fail | fail | fail |
| Q21 | fail | fail | fail | pass | pass |
| Q22 | fail | fail | fail | fail | fail |
| Q23 | fail | fail | pass | pass | pass |
| Q24 | pass | pass | pass | pass | pass |
| Q25 | fail | fail | fail | pass | pass |
| Q26 | pass | pass | pass | pass | pass |
| Q27 | fail | fail | fail | pass | pass |
| Q28 | fail | fail | fail | fail | fail |
| Q29 | pass | pass | pass | pass | pass |
| Q30 | pass | pass | pass | pass | pass |

## Scoring Policy & Provenance

- Scorer version: `scorer_v3_1`
- Selected scoring policy: `strict_historical` (legacy default)
- Metadata & hashes: `metadata.json`
