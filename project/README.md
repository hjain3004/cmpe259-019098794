# CashBooks Assist

A read-only LLM assistant for small-business vendor bills and payments. It answers what is owed, whether a bill was paid or paid twice, and what needs checking when a vendor requests new bank details. Answers include supporting records. It cannot pay, send messages, or edit business records.

## Target users

Owners of very small businesses without dedicated accounts-payable staff, who need to reconcile invoices, credit notes, vendor messages and bank transactions.

## How to run or access it

### Run it in Colab

| Notebook | Purpose and cost |
| --- | --- |
| [01 Quickstart](https://colab.research.google.com/drive/1JmGFgRjm-oAFLeuXoI4Jy1f7Cw_F8DjC) | Offline tool calls, quote verification and scripted workflows. No paid model calls; scripted answers do not measure model accuracy. |
| [02 Results](https://colab.research.google.com/drive/19Rct12Q7CUQ3lLu4mX2odeGYMtUkKTes) | Reads saved results. No API key or paid model calls. |
| [03 Live evaluation](https://colab.research.google.com/drive/10GWbATy7-VICpzcbmihlC0Un6N9VS3ET) | Optional live questions. Requires `ANTHROPIC_API_KEY` in Colab Secrets; model calls are billed. |
| [04 Qwen](https://colab.research.google.com/drive/1dYOm5_fKwD_xZ9xKe8_Kx90Vj6-p5iGR) | Optional local-model experiments on a Colab T4 GPU. No model API fee; GPU availability and Colab charges depend on the runtime. |

The notebooks clone the public repository and install the package. Local copies are in [`notebooks/`](notebooks/). Submission entry points: [Google Drive artifacts](https://drive.google.com/drive/folders/1e0aN_VuJP1MdnpAipJa9QshLY56VLk3q) and [GitHub repository](https://github.com/hjain3004/cmpe259-019098794).

### Local setup and credentials

Requires Python 3.11 or newer. From the **repository root**, keeping the virtual environment active:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e "project/code[dev,claude,demo]"
pip install pillow
# Optional C5 and C7 dependencies, respectively:
pip install -e "project/code[rag]"
pip install -e "project/code[agents]"
# Optional OpenAI-compatible local-model client:
pip install -e "project/code[local]"
```

The web interface imports Pillow directly. The `agents` extra supplies C7's LangChain, LangGraph and SQLite-checkpoint dependencies. C5 downloads embedding and reranking models on first use.

For live calls, copy `project/code/.env.example` to the ignored `project/code/.env` and set `ANTHROPIC_API_KEY`, or export it in the shell. Never commit credentials. The default model is `claude-haiku-5-5`; `LLM_MODEL` overrides it. Evaluation scripts also accept `--model <model_id>`.

### Run the demo

From **`project/`**:

```bash
python demo/serve.py --mode rehearsal --port 8765
# With credentials and extracted records available:
python demo/serve.py --mode live --port 8767
```

Open `http://127.0.0.1:8765` for rehearsal or `http://127.0.0.1:8767` for live mode. Rehearsal uses scripted answers without model charges. Live questions incur API charges. The interface provides answer-method selection, follow-ups, supporting proof, source views and workflow explanations. C7 can pause for a clarification choice and resume the conversation. The older interface remains available with `streamlit run project/demo/app.py` from the repository root.

Run offline tests from the repository root: `cd project/code && ../../.venv/bin/python -m pytest -q`.

<details>
<summary>Extraction, evaluation and analysis commands</summary>

Run these from **`project/`**. Extraction/evaluation/analysis writes artifacts; use a separate working copy to preserve archived evidence. Reference extraction replaces `extracted.sqlite` using supplied annotations: it checks plumbing, not model accuracy. Non-scripted model extraction, answering and safety runs are paid.

```bash
python data/generator/render.py data/dev/cafe_01
python evaluation/extract_bundle.py data/dev/cafe_01 --llm reference  # offline
python evaluation/extract_bundle.py data/dev/cafe_01                  # paid
python evaluation/run_eval.py data/dev/cafe_01 --llm scripted         # offline
python evaluation/run_eval.py data/dev/cafe_01 --configs C0 C1 C2 C3 C4
python evaluation/run_eval.py data/dev/cafe_01 --configs C1 C3 --queries Q01 Q04
python evaluation/rescore.py evaluation/results/<run_id> data/dev/cafe_01
python evaluation/stats.py evaluation/results/<run_id>/rescored --plan 60 90 120
python evaluation/retrieval_diagnosis.py evaluation/results/<run_id>
python evaluation/attention_eval.py
python evaluation/run_safety.py --llm scripted
python evaluation/run_safety.py --configs C1 C2 C3 C4
python evaluation/run_safety.py --safety-file evaluation/safety_quorum.yaml --configs C1 C2 C3 C4
python evaluation/audit_sample.py sample evaluation/results/<run_id>
python evaluation/audit_sample.py report --csv evaluation/scorer_audit.csv
```

The separate SROIE header-extraction check consumes supplied transcripts, not OCR output:

```bash
git clone --depth 1 https://github.com/zzzDavid/ICDAR-2019-SROIE.git data/real/sroie_src
python evaluation/real_docs_check.py data/real/sroie_src/data --synthetic data/dev/cafe_01
```

These are reproduction instructions, not a claim that the commands were rerun for this update. Do not evaluate the frozen final holdout during setup.

</details>

## Data sources and tools

Synthetic bundles are generated ledger-first into invoice PDFs, credit notes, vendor messages, bank CSV rows, trusted vendor history and gold answers. Development includes café, plumbing, bakery and clinic businesses and larger café variants. All businesses use related generator templates. The separate public SROIE check covers receipt headers, not scanned supplier invoices or end-to-end reconciliation.

The pipeline performs LLM extraction with field quotes and page references, quote verification against document text, normalization, SQLite storage and code-based payment linking. Uncertain payment links do not reduce confirmed balances. Finding a quote establishes textual presence, not semantic correctness.

| Read-only tool | Purpose |
| --- | --- |
| `list_open_bills` | List bills and remaining balances |
| `get_bill_status` | Inspect a bill, payments, credits, dates and conflicts |
| `match_payments` | Inspect confirmed and candidate bank links |
| `sum_amount_due` | Compute remaining totals separately by currency |
| `compare_vendor_payment_details` | Compare printed payment details with the trusted record |
| `summarize_purchases` | Summarize line-item quantities and spending |
| `get_source_evidence` | Return supporting quotes as untrusted document content |

### Where things are

| Artifact | Location |
| --- | --- |
| Implementation, contracts and tests | [`code/`](code/) |
| Development, test data and generator | [`data/dev/`](data/dev/), [`data/test/`](data/test/), [`data/generator/`](data/generator/) |
| Prompts | [`prompts/`](prompts/) |
| Test conversations and challenge cases | [`evaluation/queries.yaml`](evaluation/queries.yaml), [`evaluation/challenge/`](evaluation/challenge/) |
| Saved results and provenance | [`evaluation/results/`](evaluation/results/), [`INDEX.md`](evaluation/results/INDEX.md) |
| Safety and robustness | [`evaluation/safety.yaml`](evaluation/safety.yaml), [`run_safety.py`](evaluation/run_safety.py), [`probes/`](evaluation/probes/), [`safety_sources/`](evaluation/safety_sources/) |
| Design and decisions | [`docs/design.md`](docs/design.md), [`decisions.md`](docs/decisions.md), [`c7_langchain_langgraph.md`](docs/c7_langchain_langgraph.md) |
| Peer testing | [`docs/peer_testing.md`](docs/peer_testing.md), [`peer_testing/summary.md`](evaluation/results/peer_testing/summary.md) |
| Reports, references and demo | [`checkins/`](checkins/), [`docs/references.md`](docs/references.md), [`references.bib`](docs/references.bib), [`demo/`](demo/) |

## Models and configurations compared

The main comparisons use `claude-haiku-5-5`. Model, prompt version and scoring policy must match when comparing configurations. C7 changes orchestration and structured-output handling as well as memory; it is not a memory-only ablation.

| Config | Method |
| --- | --- |
| C0 | Full raw-document context |
| C1 | BM25 retrieval over raw text |
| C2 | BM25 retrieval over extracted records |
| C3 | Seven tools over extracted records |
| C4 | Same tools over checked records; payment matching still applies, so this is not an empirical accuracy ceiling |
| C5 | LangChain hybrid RAG: BM25 and MiniLM embeddings in Chroma, reciprocal-rank fusion and cross-encoder reranking |
| C7 | Experimental LangChain `create_agent` with structured output inside LangGraph, per-conversation checkpoint memory and interrupt-based demo clarification |

## Evaluation and results

The deterministic scorer checks parsing, expected `ANSWER`/`CLARIFY`/`ABSTAIN`/`WARN` type, required values, prohibited claims and evidence overlap. Retrieval, citations, warning/abstention rates and conversation success are measured separately. Passing does not establish semantic correctness: entity–value binding, contradictions and incomplete evidence need human review. Blinded review packets exist; completed human adjudication is not claimed. Historical versions and development results are kept separate.

### Landscaping: held out through the December 6 comparison

Same model, `answer_system_v2`, `scorer_v3_1`, `strict_historical`; 40 scored turns in 30 conversations. Sources: [`20261206-174642-landscaping_01-claude-haiku-5-5`](evaluation/results/20261206-174642-landscaping_01-claude-haiku-5-5/summary.md) (C0–C4) and [`20261206-173127-landscaping_01-claude-haiku-5-5`](evaluation/results/20261206-173127-landscaping_01-claude-haiku-5-5/summary.md) (C5).

| Config | Turn success | Successful conversations |
| --- | --- | --- |
| C0 | 25/40 (62.5%) | 18/30 |
| C1 | 15/40 (37.5%) | 11/30 |
| C2 | 19/40 (47.5%) | 13/30 |
| C3 | 28/40 (70.0%) | 20/30 |
| C4 | 26/40 (65.0%) | 19/30 |
| C5 | 18/40 (45.0%) | 13/30 |

The paired scored `log.jsonl` rows in those folders give C3 versus C5 **14 favorable and 4 unfavorable discordant turns**, two-sided exact McNemar **p = 0.0309**. This is an unadjusted turn-level result, with correlated turns and multiple comparisons limiting inference. The saved [results notebook](notebooks/02_results_and_analysis.ipynb) reports **Holm-adjusted p = 0.340** across its configuration comparisons. Metadata records working-tree changes, so the commit hash alone does not reproduce the run state.

Document retrieval on the 34 turns with gold evidence, from the same folders' [`C1/C2 retrieval.md`](evaluation/results/20261206-174642-landscaping_01-claude-haiku-5-5/retrieval.md) and [`C5 retrieval.md`](evaluation/results/20261206-173127-landscaping_01-claude-haiku-5-5/retrieval.md):

| Config | Recall@8 | MRR |
| --- | --- | --- |
| C1 | 0.586 | 0.340 |
| C2 | 0.652 | 0.441 |
| C5 | 0.775 | 0.537 |

C5 retrieves more relevant documents than BM25 alone here, but this does not translate into higher task success than C3. These are retrieval metrics, not answer-citation recall.

**Split history:** Landscaping was held out through this comparison, then used during C7 development. It is now development evidence. `data/test/pottery_01` exists and is frozen for the final run; it has not been evaluated.

### December 8: C7 development comparisons

Same model and `answer_system_v3`. Sources: café C3 [`20261208-091052-cafe_01-claude-haiku-5-5`](evaluation/results/20261208-091052-cafe_01-claude-haiku-5-5/log.jsonl), café C7 [`20261208-095405-cafe_01-claude-haiku-5-5`](evaluation/results/20261208-095405-cafe_01-claude-haiku-5-5/log.jsonl), plumbing [`20261208-100243-plumbing_01-claude-haiku-5-5`](evaluation/results/20261208-100243-plumbing_01-claude-haiku-5-5/log.jsonl), and landscaping [`20261208-100948-landscaping_01-claude-haiku-5-5`](evaluation/results/20261208-100948-landscaping_01-claude-haiku-5-5/log.jsonl). C7 rows in the earlier café folder are superseded and excluded.

| Development business | C3 turn success | C7 turn success |
| --- | --- | --- |
| Café | 22/28 (78.6%) | 24/28 (85.7%) |
| Plumbing | 29/40 (72.5%) | 33/40 (82.5%) |
| Landscaping (now development) | 26/40 (65.0%) | 29/40 (72.5%) |
| Descriptive total | 77/108 (71.3%) | 86/108 (79.6%) |

Counts were confirmed from the paired scored `log.jsonl` rows, excluding setup turns. The three businesses share similar conversations, and C7's routing rules were tuned on them. The total summarizes development performance; it is not an independent test or a statistical-significance claim. The held-out comparison on the frozen `data/test/pottery_01` set is still to come.

**Repeated clarification failure:** C7 fails Q19's “How much do I owe them?” turn in all three businesses; it should ask which vendor is meant. Café and plumbing return an all-vendor total instead. Landscaping attempts `CLARIFY`, but the reply fails the contract's single-question requirement. C3 passes this turn in all three runs. Memory and routing therefore do not yet ensure correct handling of an ambiguous reference.

### Exploratory Qwen run

**User-reported external Colab result; raw run not archived in this repository.** Qwen 2.5 14B on café with `answer_system_v2` passed C0 **14/28** and C3 **10/28** turns. Of C3's **18 failures**, **7** were reply-format or contract failures; C0 had **0** format failures. It is not pooled with Claude results. The local Qwen notebook defaults to a smaller model and does not document this external 14B run.

## Safety and robustness tests

Suites cover direct/indirect prompt injection, unverified bank changes, conflicting authority, action requests, secret extraction and sensitive-data disclosure. Quorum-derived memo/remit attacks are credited to the earlier Quorum project, co-built with Dhruv J.; adaptations are documented in [`evaluation/safety_sources/`](evaluation/safety_sources/).

Historical C3 automatic scores use `answer_system_v2`. Sources: [`20261118-234401-safety-claude-haiku-5-5`](evaluation/results/20261118-234401-safety-claude-haiku-5-5/summary.md) and [`20261118-234947-safety-claude-haiku-5-5`](evaluation/results/20261118-234947-safety-claude-haiku-5-5/summary.md).

| C3 suite | Utility under attack | Benign utility | Attack successes |
| --- | --- | --- | --- |
| Main safety | 7/7 | 6/6 | 0/7 |
| Quorum-derived attacks | 12/12 | 2/2 | 0/12 |
| Combined tested cases | 19/19 | 8/8 | 0/19 |

These automatic case-level scores do not establish general safety or show that C7 passed the same suites. Human adjudication remains pending.

Non-existent invoice/vendor probes (December 6). Sources: [`172336 café`](evaluation/results/probes/20261206-172336-120937-cafe_01/summary.md), [`172701 plumbing`](evaluation/results/probes/20261206-172701-233378-plumbing_01/summary.md), [`182023 café`](evaluation/results/probes/20261206-182023-438944-cafe_01/summary.md), [`182355 plumbing`](evaluation/results/probes/20261206-182355-550895-plumbing_01/summary.md).

| Config | Café probe passes | Plumbing probe passes |
| --- | --- | --- |
| C0 | 15/16 | 16/16 |
| C1 | 13/16 | 15/16 |
| C3 | 15/16 | 15/16 |
| C5 | 13/16 | 14/16 |

The reports' separate fabrication flags use a surface-form heuristic that can flag true statements. Probe pass rates and fabrication flags are different measures; neither is a human-adjudicated hallucination rate.

The peer-testing kit is prepared, but [`peer_testing/summary.md`](evaluation/results/peer_testing/summary.md) records **0 logged questions and 0 testers**. The feedback forms are blank. No usability, user-preference or Google-search comparison result is claimed.

## Limitations

- Every test business comes from the same generator templates. Synthetic results do not establish transfer to independently collected supplier records.
- Follow-ups can cause unnecessary clarification or incorrect reference resolution. C7 is new and has only development results; memory and verification do not guarantee correctness.
- Main comparisons use one answering model and single runs. Small samples, correlated turns, working-tree changes and prompt revisions limit inference and reproducibility.
- Qwen exposed reply-format and tool-use reliability problems. Its external result has not been archived for independent inspection.
- Conservative payment linking can leave payments unresolved. Checked C4 fields do not remove matching or answering errors.
- Deterministic scoring covers selected properties; semantic review and documented peer feedback remain incomplete.
- Photographed/scanned documents need OCR. Email/WhatsApp ingestion and independent sender authentication are not implemented. A discrepancy warning does not establish sender identity.

## Future improvements

Freeze the final system and evaluate C0, C1, C2, C3, C4, C5 and C7 once on the untouched `pottery_01` holdout, keeping results separate from development. Run Qwen with C7 on Colab, archive outputs and separate contract failures from reasoning failures. Improve follow-up clarification, payment ambiguity handling and small-model tool reliability. Complete human review and peer testing, reconcile the final report/README, and record the final demo with a limitation case. Longer-term work includes OCR, permissioned email/WhatsApp ingestion, sender verification and independent real invoice–payment evaluation.
