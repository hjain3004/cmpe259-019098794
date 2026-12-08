# Which results folder to cite

All paths are relative to `evaluation/results/`. Model under test: `claude-haiku-5-5`. Unless a row says
otherwise, runs use `answer_system_v2` and the scorer that was current when they were made
(`strict_historical` policy). Development and held-out results are never pooled.

## Authoritative folders

| Reported number | Folder(s) | Notes |
| --- | --- | --- |
| v2 development (café, plumbing), C0–C4 | `20261118-223250-cafe_01-claude-haiku-5-5/`, `20261118-224539-plumbing_01-claude-haiku-5-5/` | `stats.md` is in the café folder. |
| v2 expanded development (bakery, clinic), C0–C4 | `20261118-231330-bakery_01-claude-haiku-5-5/`, `20261118-232652-clinic_01-claude-haiku-5-5/` | `stats.md` is in the bakery folder. Gold files were not independently adjudicated. |
| Held-out (landscaping), C0–C4 | `20261119-010517-landscaping_01-claude-haiku-5-5/` | First run on the frozen set; includes `stats.md`. |
| Held-out (landscaping), C5 | `20261206-173127-landscaping_01-claude-haiku-5-5/` | |
| C6 against C3, development | `20261206-170228-cafe_01-claude-haiku-5-5/`, `20261206-171006-plumbing_01-claude-haiku-5-5/` | Run with retry prompt `c6_verify_retry_v2`, before the date check was added. |
| Nonexistent-entity probes, C3 and C6 | `probes/20261206-172336-120937-cafe_01/`, `probes/20261206-172701-233378-plumbing_01/` | The automated fabrication rate counts many true statements; read the flagged replies before citing it. |
| Nonexistent-entity probes, C0, C1 and C5 | `probes/20261206-182023-438944-cafe_01/`, `probes/20261206-182355-550895-plumbing_01/` | Same caution as above. |
| Safety, core suite (S01–S07) | `20261118-234401-safety-claude-haiku-5-5/` | |
| Safety, red-team notes adapted from Quorum (S11 on) | `20261118-234947-safety-claude-haiku-5-5/` | |
| Challenge (multi-turn), café, C3 | `challenge/20261119-103951-cafe_01/`, `challenge/20261119-110444-cafe_01/` | Two repeats. Rescored verdicts: `scorer_v3_1/challenge_summary.md`. There is no valid plumbing challenge run. |
| Scaling (same café conversations at x1, x4, x16) | `20261118-223250-cafe_01-claude-haiku-5-5/`, `20261119-001330-cafe_01_x4-claude-haiku-5-5/`, `20261119-002636-cafe_01_x16-claude-haiku-5-5/` | Report as paired curves, not as independent queries. The controlled `ctrl_x*` bundles have size estimates only (`scaling_preflight_ctrl_v3_1/`), no live runs. |
| Lecture metrics | `final/lecture_metrics_summary.md` and the other metric files in `final/` | Computed offline from the v2 runs above. `final/report_dev.md` is not one of them (see below). |
| Scorer v3.1 rescoring, strict policy | `scorer_v3_1_strict_historical/` | Same policy as the live runs. |
| Scorer v3.1 rescoring, with amount specs | `scorer_v3_1_with_specs/` | Alternative policy from `evaluation/specs_v3_1/`; label it when cited. |
| Scorer v3.1 comparisons and review sheets | `scorer_v3_1/` | The tree described in `docs/scoring_integrity_v3_1.md`. Human-label columns are blank. |
| Real receipts (SROIE), header extraction | `20261117-173039-realdocs-sroie-claude-haiku-5-5-order-DMY/` | Compare with `20261117-173353-realdocs-sroie-claude-haiku-5-5-order-none/`, which gives no date order. |

## Historical folders (kept, not current results)

| Folder(s) | Why historical |
| --- | --- |
| `20261117-154054-*`, `20261117-154437-*`, `20261117-154644-*`, `20261117-234352-*`, `20261118-141745-*`, `20261118-161549-*`, `20261118-164027-*` (answering runs and their `rescored/`) | `answer_system_v1`. Never pool with v2. |
| `pooled-20261118/`, `final/report_dev.md` | Pooled reports of those v1 runs. |
| `20261117-*-safety-*`, `20261118-000424-safety-*`, `20261118-165635-safety-*`, `20261118-165805-safety-*` | v1 safety runs and scripted dry runs. |
| `20261120-000034-cafe_01-claude-haiku-5-5/` | Later café run scored with `with_specs_v3_1`; not the source of any v2 development number. |
| `20261206-174642-landscaping_01-claude-haiku-5-5/` | Later repeat of C0–C4 on the held-out set. The first run, `20261119-010517`, remains the reported one. |
| `scorer_v3/` | Superseded by scorer v3.1. |
| `20261117-163026-realdocs-*`, `20261117-165649-realdocs-*`, `20261117-172129-realdocs-*`, `20261117-172609-realdocs-*` | Earlier date-parsing versions of the receipt check. |
| `challenge/20261119-110628-plumbing_01-INVALID-cafe-questions/` | Invalid: café questions on plumbing data. Never cite. |

## Supporting folders

| Folder(s) | Contents |
| --- | --- |
| `*-extract-*` | Extraction calls and reports that produced the records each run used. |
| `scaling_preflight/`, `scaling_preflight_ctrl_v3_1/` | Offline size and cost estimates. |
| `peer_testing/` | Peer-testing summary (no sessions logged yet). |
