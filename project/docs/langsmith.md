# LangSmith for CashBooks Assist

LangSmith shows what every configuration did on every question, and lets you compare saved runs. Nothing here is on by default. All commands run from `project/`.

## 1. Turn tracing on

Set these in the shell that starts the evaluation or the demo:

```bash
export LANGSMITH_TRACING=true
export LANGSMITH_API_KEY=...            # never commit it
export LANGSMITH_ENDPOINT=https://api.smith.langchain.com   # EU workspace: https://eu.api.smith.langchain.com
export LANGSMITH_AGENT_ID=cashbooks-assist
export LANGSMITH_AGENT_ENVIRONMENT=local
```

With `LANGSMITH_TRACING` unset the code runs exactly as before and sends nothing. Check the setup first (it sends one tiny test run and explains a 401, a 403 or a wrong region; it never prints the key):

```bash
../.venv/bin/python evaluation/langsmith_check.py
```

Setup: [agent and environment](https://docs.langchain.com/oss/python/langchain/observability#select-an-agent-and-environment), [log traces to an agent](https://docs.langchain.com/langsmith/log-traces-to-agent), [regions](https://docs.langchain.com/langsmith/regions-faq).

## 2. Where the traces appear

In LangSmith open the agent `cashbooks-assist`, environment `Local`, and its Tracing page. Each answered turn is one trace named `<configuration> turn` (for example `C3 turn`), written by `evaluation/run_eval.py` and by the web demo. Inside it:

| Configuration | What is inside the turn |
| --- | --- |
| C0 | one `llm` run |
| C1, C2 | a `retriever` run (BM25, with the passages it returned), then one `llm` run |
| C3, C4 | a `C3 tool loop` chain: one `llm` run per model call (with token counts) and one `tool` run per tool call (name, arguments, result) |
| C5 | a `retriever` run for the BM25 candidates, then one `llm` run. The dense lookup and the reranker are plain function calls, not LangChain runs, so they do not appear on their own |
| C7 | LangChain's and LangGraph's own runs, nested under the turn: the workflow steps, and the agent's model and tool calls |

Extraction runs are not traced. Other scripts that call a configuration directly (probes, safety, challenge) are not wrapped in a turn run, so a C3 call there shows up as a trace of its own named `tool loop`.

## 3. Filter by configuration

Every turn carries the tags `<configuration>` and `<bundle>`, and the metadata `configuration`, `run_id`, `query_id`, `turn_index`, `prompt_version`, `bundle` and, for C7, `thread_id`. On the Tracing page add a filter on tag `C7`, or on metadata `configuration = C3`, or search the name `C3 turn`. All turns of one evaluation share a `run_id`. See [add metadata and tags](https://docs.langchain.com/langsmith/add-metadata-tags) and [filter traces](https://docs.langchain.com/langsmith/filter-traces-in-application).

## 4. Compare saved runs as experiments

No model is called. Look at the plan first, then upload:

```bash
../.venv/bin/python evaluation/langsmith_sync.py evaluation/results/20261208-100948-landscaping_01-claude-haiku-5-5 --configs C3 C7 --dry-run
../.venv/bin/python evaluation/langsmith_sync.py evaluation/results/20261208-100948-landscaping_01-claude-haiku-5-5 --configs C3 C7
```

Each configuration becomes an experiment named `<bundle> <configuration> <run date>` in the dataset `cashbooks-<bundle>`, one row per scored turn, with our own scores (success, answer type, exact values, citation recall and precision) as feedback. Upload C3 and C7 into the same dataset, even from two folders (the café's are in `20261208-091052` for C3 and `20261208-095405` for C7), then in LangSmith open Datasets & Experiments, tick both experiments and choose Compare: the same questions appear side by side. Upload the same run twice by adding `--suffix again`.

The script uses LangSmith's upload endpoint for experiments run outside LangSmith ([docs](https://docs.langchain.com/langsmith/upload-existing-experiments)); the installed SDK has no method for it, so it calls the endpoint through the SDK client. Rows are matched by a fixed ID per turn. The logs have no per-turn timestamps, so row times are rebuilt from each turn's logged latency; token counts are in each row's metadata, not in LangSmith's token columns. See [comparing experiments](https://docs.langchain.com/langsmith/compare-experiment-results).

## 5. LangGraph Studio for C7

`langgraph.json` serves C7 on `data/dev/cafe_01` in demo mode (`code/src/cashbooks/studio.py`), so a question that fits several bills stops and asks, as in the web demo. Studio's server keeps the thread state itself. The model and key come from the demo's settings (`code/.env`, which the CLI reads; it is not opened by the project).

The CLI needs `protobuf<7`, and the project environment has 7.x, so install it in a separate environment instead of changing the project one:

```bash
uv venv ~/.venvs/cashbooks-studio --python 3.14
uv pip install --python ~/.venvs/cashbooks-studio/bin/python -e './code[agents]'
~/.venvs/cashbooks-studio/bin/langgraph dev        # start it here, in project/
```

Open the Studio link it prints (`https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024`; add `--tunnel` if your browser blocks localhost). Choose the graph `c7` and type a question as a chat message, for example `Did I pay the Greenway bill?`. The run stops at an interrupt that lists GP-221 and GP-228. Pick one and resume, or resume with `__cancel__` to drop the question. A follow-up in the same thread uses the remembered bill. The server writes its state to `.langgraph_api/` in `project/`; delete it freely.

Checked on Python 3.14.6 with `langgraph-cli 0.5.1`: the server starts, lists `c7`, and over its API an interrupt, a cancel, a chat message and a missing invoice all behaved as above. The Studio web page itself was not opened. Docs: [Studio](https://docs.langchain.com/langsmith/studio), [CLI](https://docs.langchain.com/langsmith/cli), [`langgraph.json`](https://docs.langchain.com/langsmith/application-structure).

## 6. Free-plan limit

A Developer account without a card on file may ingest 5,000 traces a month; after that LangSmith answers 429 and new traces are dropped until the month resets ([usage and billing](https://docs.langchain.com/langsmith/usage-and-billing)). A turn is one trace, so a 40-turn bundle on one configuration costs 40. Tracing failures are logged and never stop an answer.
