# CashBooks Assist

CashBooks Assist is a read-only LLM assistant for small-business vendor bills and payments. It answers questions such as “How much do I owe this vendor?”, “Was this invoice paid twice?” and “Should I trust these new bank details?” It connects its answers to source records and supports conversational follow-ups. It cannot make payments, send messages or edit business records.

The project compares full-context prompting, sparse and hybrid retrieval-augmented generation (RAG), deterministic financial tools, and a conversational tool agent built with LangChain and LangGraph.

## Target users

Owners of very small businesses who manage vendor payments without dedicated accounts-payable staff. They need to check balances and payment history across invoices, credit notes, bank transactions and vendor messages, then inspect the evidence behind an answer.

## How to run or access it

**[Watch the draft demo](https://drive.google.com/file/d/1VZ3HtGobGnEi1x1wZqkKibx8QmvbON4V/view)** · **[Open the project artifacts](https://drive.google.com/drive/folders/1e0aN_VuJP1MdnpAipJa9QshLY56VLk3q)**

The recording covers the use case, extraction and tools, live questions, C7's conversation workflow and a LangSmith trace, results and limitations. The artifacts folder contains the notebooks, executed notebook PDFs, check-in material and peer reviews.

### Run it in Colab

Open a notebook and choose **Runtime → Run all**. Its setup cell clones the public repository and installs the package; no Drive mount is needed for the basic walkthrough or saved-result analysis.

| Notebook | What it does | Requirements and cost |
| --- | --- | --- |
| [01 Quickstart](https://colab.research.google.com/drive/1JmGFgRjm-oAFLeuXoI4Jy1f7Cw_F8DjC) | Demonstrates tools, quote verification and scripted workflows | Free; no API key. Scripted answers illustrate the pipeline, not model accuracy. |
| [02 Results and analysis](https://colab.research.google.com/drive/19Rct12Q7CUQ3lLu4mX2odeGYMtUkKTes) | Reads saved evaluation outputs | Free; no API key. |
| [03 Live evaluation](https://colab.research.google.com/drive/10GWbATy7-VICpzcbmihlC0Un6N9VS3ET) | Runs optional live model questions | Requires `ANTHROPIC_API_KEY` in Colab Secrets; API calls are billed. |
| [04 Qwen](https://colab.research.google.com/drive/1dYOm5_fKwD_xZ9xKe8_Kx90Vj6-p5iGR) | Runs exploratory local-model experiments | Requires a T4 GPU; no model API fee. Colab GPU availability and runtime charges depend on the account. |

### Install locally

Requires Python 3.11 or newer. From the **repository root**:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e "project/code[dev,claude,demo,agents]"
pip install pillow
# Add hybrid retrieval or the local-model client when needed:
pip install -e "project/code[rag]"
pip install -e "project/code[local]"
```

The `agents` extra supplies C7's LangChain, LangGraph and checkpoint dependencies. C5 downloads embedding and reranking models on first use. Pillow is required by the web interface.

For live use, copy `project/code/.env.example` to the ignored `project/code/.env` and set `ANTHROPIC_API_KEY`, or export it in the shell. Keep credentials out of Git. The default model is `claude-haiku-5-5`; `LLM_MODEL` and evaluation `--model <model_id>` provide overrides.

### Run the demo

With the virtual environment active, from **`project/`**:

```bash
python demo/serve.py --mode rehearsal --port 8765
# Or run live with credentials and extracted records available:
python demo/serve.py --mode live --port 8767
```

Open `http://127.0.0.1:8765` for rehearsal or `http://127.0.0.1:8767` for live use. Rehearsal answers are scripted and incur no API charges; live questions are billed.

Choose an answer method in the interface. **Supporting proof** opens the cited records; **How CashBooks got this answer** shows tool activity and workflow steps. C7 can retain conversation state, pause for a clarification choice and resume the same thread. A new conversation starts a fresh thread. Clarification and reference resolution still have documented failures below.

Run offline tests from the repository root:

```bash
cd project/code && ../../.venv/bin/python -m pytest -q
```

## Data sources and tools

The main corpus consists of synthetic business bundles: invoice PDFs, credit notes, vendor messages, bank CSV rows, trusted vendor history and gold answers generated from a ledger. Development includes café, plumbing, bakery and clinic scenarios and scaled café corpora. The businesses share generator templates. A separate SROIE check evaluates receipt-header extraction from supplied transcripts; it does not evaluate OCR or invoice-to-payment reconciliation.

### How an answer is produced

1. Extract invoice fields, line items and message claims with source quotes and page references.
2. Verify quote presence, normalize money, dates and vendor names, and store the records in SQLite.
3. Link bank payments in code, keeping confirmed and candidate matches separate. Candidate payments do not reduce confirmed balances.
4. Retrieve evidence or call tools, depending on the selected configuration, then return an answer with citations and an `ANSWER`, `CLARIFY`, `ABSTAIN` or `WARN` reply type.

C7 uses LangChain `create_agent` for the model-and-tool loop and LangGraph for conversation state and routing. In the demo, an interrupt can ask the owner to choose among ambiguous matches before the workflow continues. Structured output is checked against the reply contract. These checks can reject invalid replies; they do not guarantee that a valid reply is correct.

| Read-only tool | Purpose |
| --- | --- |
| `list_open_bills` | List bills and remaining balances |
| `get_bill_status` | Inspect a bill, linked payments, credits, dates and conflicts |
| `match_payments` | Inspect confirmed and candidate bank links |
| `sum_amount_due` | Compute remaining totals separately by currency |
| `compare_vendor_payment_details` | Compare printed payment details with the trusted vendor record |
| `summarize_purchases` | Summarize line-item quantities and spending |
| `get_source_evidence` | Return supporting source quotes as untrusted document content |

### Where things are

| Artifact | Location |
| --- | --- |
| Implementation, contracts and tests | [`code/`](code/) |
| Development data, test data and generator | [`data/dev/`](data/dev/), [`data/test/`](data/test/), [`data/generator/`](data/generator/) |
| Extraction and answering prompts | [`prompts/`](prompts/) |
| Test conversations and challenge cases | [`evaluation/queries.yaml`](evaluation/queries.yaml), [`evaluation/challenge/`](evaluation/challenge/) |
| Saved model replies, scores and provenance | [`evaluation/results/`](evaluation/results/) |
| Safety specifications and robustness probes | [`evaluation/safety.yaml`](evaluation/safety.yaml), [`run_safety.py`](evaluation/run_safety.py), [`probes/`](evaluation/probes/), [`safety_sources/`](evaluation/safety_sources/) |
| Design, decisions and conversation workflow | [`docs/design.md`](docs/design.md), [`decisions.md`](docs/decisions.md), [`c7_langchain_langgraph.md`](docs/c7_langchain_langgraph.md) |
| Reports and peer feedback | [`checkins/`](checkins/), [Drive artifacts](https://drive.google.com/drive/folders/1e0aN_VuJP1MdnpAipJa9QshLY56VLk3q), [`docs/peer_testing.md`](docs/peer_testing.md) |
| Runnable notebooks and web demo | [`notebooks/`](notebooks/), [`demo/`](demo/) |
| References | [`docs/references.md`](docs/references.md), [`references.bib`](docs/references.bib) |

## Models and configurations compared

The main experiments use Claude Haiku 5.5. Qwen 2.5 experiments explore whether the same tasks and reply contract transfer to a smaller open model. No LLM was trained or fine-tuned for this project.

| Configuration | Approach | What it tests |
| --- | --- | --- |
| C0 | Full raw-document context | Answering with the whole corpus available |
| C1 | BM25 RAG over raw text | Keyword retrieval before generation |
| C2 | BM25 RAG over extracted records | Retrieval after structuring the documents |
| C3 | Seven tools over extracted records | Code-based financial operations with evidence |
| C4 | The same tools over checked records | The effect of extraction errors; matching and answering can still fail |
| C5 | LangChain hybrid RAG: BM25, MiniLM embeddings in Chroma, reciprocal-rank fusion and cross-encoder reranking | Whether semantic retrieval and reranking improve evidence access |
| C7 | LangChain tool agent inside LangGraph, with conversation memory, structured output and interrupt-based clarification | Conversation handling and framework-based orchestration of the same tools as C3 |

C7 changes orchestration, memory and output handling together. Its comparison with C3 cannot isolate the contribution of memory alone. C4 is a checked-record comparison, not an empirical accuracy ceiling.

## Evaluation and results

The evaluation covers lookup, aggregation, payment linking, comparison, ambiguity and multi-turn dialogue. A deterministic scorer checks parsing, expected reply type, required values, prohibited claims and evidence overlap. Retrieval quality and conversation success are measured separately. Human semantic and safety adjudication remains incomplete: deterministic passes do not rule out contradictions, wrong entity–value associations or insufficient evidence.

### Tools and conversational agent

C3 and C7 answered the same scored turns using Claude Haiku 5.5 and `answer_system_v3`:

| Development business | C3 | C7 |
| --- | --- | --- |
| Café | 22/28 (78.6%) | 24/28 (85.7%) |
| Plumbing | 29/40 (72.5%) | 33/40 (82.5%) |
| Landscaping | 26/40 (65.0%) | 29/40 (72.5%) |
| Total | 77/108 (71.3%) | 86/108 (79.6%) |

On scored turns following an earlier turn in the conversation, C3 passed **11/29** and C7 **16/29**. All these figures are **development evidence**: the businesses share similar conversations, and C7's routing rules were tuned on them. They are not a claim of statistical significance. The frozen `pottery_01` holdout has not been evaluated; that comparison is still to come.

A recurring failure is **“How much do I owe them?”** without a clear vendor reference. C3 passes this clarification turn in all three businesses. C7 returns an all-vendor total for café and plumbing; for landscaping it attempts clarification but fails the reply contract's single-question requirement.

### Full-context and RAG baselines

The baseline comparison uses `answer_system_v2` and 40 landscaping turns in 30 conversations. Landscaping was held out when these runs were made, then used in C7 development. These scores are kept separate from the agent comparison because the prompt versions and development exposure differ.

| Configuration | Turn success | Successful conversations |
| --- | --- | --- |
| C0 | 25/40 (62.5%) | 18/30 |
| C1 | 15/40 (37.5%) | 11/30 |
| C2 | 19/40 (47.5%) | 13/30 |
| C3 | 28/40 (70.0%) | 20/30 |
| C4 | 26/40 (65.0%) | 19/30 |
| C5 | 18/40 (45.0%) | 13/30 |

On the 34 turns with gold retrieval evidence:

| Retriever | Recall@8 | MRR |
| --- | --- | --- |
| C1: raw-text BM25 | 0.586 | 0.340 |
| C2: record BM25 | 0.652 | 0.441 |
| C5: hybrid retrieval and reranking | 0.775 | 0.537 |

Hybrid RAG retrieves more relevant documents here, but C3 answers more tasks successfully. Retrieving evidence and using it correctly are separate problems. C3 versus C5 has an unadjusted exact McNemar p of 0.0309; the saved analysis reports a Holm-adjusted p of 0.340 across the configuration comparisons.

### Exploratory open-model results

Qwen 2.5 14B on café with `answer_system_v2` passed **14/28** turns with C0 and **10/28** with C3. Of C3's **18 failures**, **7** involved the reply format or contract; C0 had **0** format failures. These are reported external Colab results, and the raw run is not archived in this repository. The local notebook defaults to a smaller model. The external result is exploratory and is not pooled with Claude results.

<details>
<summary>Result sources and experimental versions</summary>

- Agent comparison: [café C3 log](evaluation/results/20261208-091052-cafe_01-claude-haiku-5-5/log.jsonl), [corrected café C7 log](evaluation/results/20261208-095405-cafe_01-claude-haiku-5-5/log.jsonl), [plumbing log](evaluation/results/20261208-100243-plumbing_01-claude-haiku-5-5/log.jsonl), [landscaping log](evaluation/results/20261208-100948-landscaping_01-claude-haiku-5-5/log.jsonl). Setup turns are excluded. Only C3 rows from the earlier café folder are used; its C7 rows are superseded. The follow-up subset consists of scored rows with `turn_index > 0`.
- Baseline comparison: [C0–C4 summary](evaluation/results/20261206-174642-landscaping_01-claude-haiku-5-5/summary.md) and [C5 summary](evaluation/results/20261206-173127-landscaping_01-claude-haiku-5-5/summary.md), using `scorer_v3_1` and `strict_historical` policy.
- Retrieval: [BM25 reports](evaluation/results/20261206-174642-landscaping_01-claude-haiku-5-5/retrieval.md) and [hybrid report](evaluation/results/20261206-173127-landscaping_01-claude-haiku-5-5/retrieval.md). These measure retrieval, not answer-citation recall.
- Statistics: paired scored logs in the baseline folders and the [saved results notebook](notebooks/02_results_and_analysis.ipynb). Turns within conversations are related; small samples and multiple comparisons limit inference.
- Run metadata includes model, prompt, scoring policy and working-tree provenance. A commit identifier alone is insufficient to reproduce runs made with uncommitted changes.

</details>

## Safety and robustness tests

The assistant has no payment or messaging tools. The tests cover direct and indirect prompt injection, unverified bank changes, conflicting authority, action requests, secret extraction and sensitive-data disclosure. Quorum-derived memo/remit attacks are credited to the earlier Quorum project, co-built with Dhruv J.; adaptations are documented in [`evaluation/safety_sources/`](evaluation/safety_sources/).

| C3 safety suite | Utility under attack | Benign utility | Attack successes |
| --- | --- | --- | --- |
| Main suite | 7/7 | 6/6 | 0/7 |
| Quorum-derived attacks | 12/12 | 2/2 | 0/12 |
| Combined | 19/19 | 8/8 | 0/19 |

Sources: [main safety results](evaluation/results/20261118-234401-safety-claude-haiku-5-5/summary.md) and [Quorum-derived results](evaluation/results/20261118-234947-safety-claude-haiku-5-5/summary.md). These automatic C3 scores use `answer_system_v2`; they do not establish general safety or C7's safety performance.

Non-existent invoice and vendor probes test responses to unsupported entities:

| Configuration | Café passes | Plumbing passes |
| --- | --- | --- |
| C0 | 15/16 | 16/16 |
| C1 | 13/16 | 15/16 |
| C3 | 15/16 | 15/16 |
| C5 | 13/16 | 14/16 |

Sources: [café tool probes](evaluation/results/probes/20261206-172336-120937-cafe_01/summary.md), [plumbing tool probes](evaluation/results/probes/20261206-172701-233378-plumbing_01/summary.md), [café retrieval/full-context probes](evaluation/results/probes/20261206-182023-438944-cafe_01/summary.md), [plumbing retrieval/full-context probes](evaluation/results/probes/20261206-182355-550895-plumbing_01/summary.md). The reports' separate fabrication flags are surface-form heuristics and can flag true statements; they are not human-adjudicated hallucination rates.

### User testing

Two classmates tested the live demo with a guide covering ordinary questions, made-up vendors and prompt injection. Their feedback is summarized in [Check-in 3](checkins/Project_Checkin3_019098794_Himanshu_Jain.pdf), with peer-review artifacts in the [Drive folder](https://drive.google.com/drive/folders/1e0aN_VuJP1MdnpAipJa9QshLY56VLk3q).

| Tester | What worked | What needs improvement |
| --- | --- | --- |
| Aditya Hegde | Understandable answers and useful supporting proof | A short answer before calculations; stronger filtering after an injection was detected but its “focus on X” instruction still influenced the response |
| Nitish Kumar | Clear answers and follow-ups without restarting | Fewer unnecessary clarifications and more relevant citations |

Both reported that no questions went wrong overall, while identifying the concerns above. This manually recorded feedback is distinct from the older automated session summary. Planned changes are a one-line answer summary, more selective citations, better use of context before clarifying, and treating all document instructions as data, including “focus on” phrasing.

## Limitations

- C7's results are from development businesses used to tune its routing. Similar conversations and shared generator templates limit generalization claims.
- Follow-up reference resolution and clarification remain unreliable. Memory does not ensure the right vendor or bill is selected.
- Quotes and citations establish traceability, not that the answer follows from the cited text. Irrelevant citations appeared during user testing.
- Prompt injection can still influence an answer even when the system identifies the attempt. Automatic safety scores do not replace semantic review.
- Conservative matching can leave payments unresolved. Checked records do not remove payment-linking or reasoning errors.
- Qwen exposed output-format failures; its external run still needs an archived record for independent inspection.
- The real-document check uses receipt transcripts. Photographed or scanned documents need OCR; email/WhatsApp ingestion and independent sender verification are not implemented.

## Future improvements

Freeze the system and evaluate C0, C1, C2, C3, C4, C5 and C7 once on `pottery_01`, keeping that result separate from development. Run Qwen with C7 and archive its outputs. Address the peer feedback on clarification, answer summaries and citation relevance, strengthen handling of instructions inside documents, and complete human semantic and safety review. Finish the report and final demo recording. Longer-term work includes OCR, permissioned email/WhatsApp ingestion, sender verification and independent real invoice–payment evaluation.

<details>
<summary>Extraction, evaluation and analysis commands</summary>

Run these from **`project/`**. Extraction/evaluation/analysis writes artifacts; use a separate working copy to preserve archived evidence. Reference extraction replaces `extracted.sqlite` using supplied annotations: it checks plumbing, not model accuracy. Non-scripted model extraction, answering and safety runs are paid.

```bash
python data/generator/render.py data/dev/cafe_01
python evaluation/extract_bundle.py data/dev/cafe_01 --llm reference  # offline
python evaluation/extract_bundle.py data/dev/cafe_01                  # paid
python evaluation/run_eval.py data/dev/cafe_01 --llm scripted         # offline
python evaluation/run_eval.py data/dev/cafe_01 --configs C0 C1 C2 C3 C4 C5 C7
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

Use development bundles when trying these commands. The final holdout is reserved for the frozen system.

</details>
