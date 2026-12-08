# Reliable C3 experiment

This is a separate evaluation workflow. It does not replace C0–C6, change their scorer or gold, or modify existing runs. Results retain the `C3` label so the standard scorer can process them; `reliability_experiment.json` identifies the different workflow and its implementation hash. Compare models using the same workflow, prompt, records, and scoring policy. Do not present this experiment as an unchanged baseline C3 run.

Version 2 adds cautious prefetching for explicit invoice total explanations and unqualified duplicate-payment questions. Duplicate candidates retain their confirmed or unconfirmed status; broad duplicate searches reject invented amount/date filters that are absent from the question and earlier successful results. The experiment currently handles a narrow, unqualified “bills due in the next N days” phrase. It computes an inclusive interval from the evaluation clock, applies the boundary to `list_open_bills`, removes bills outside the interval from the returned list, and records the requested and executed tool arguments. Other date questions are unchanged. This rule is a prototype and must be tested across development scenarios before relying on it.

The first output must satisfy the response contract and cite only IDs exposed by tool results. If it fails, one schema-constrained repair is requested. For a due-list question it checks that listed invoice numbers appear in the answer; when explaining a total, it checks for the available subtotal and tax. Both attempts, validation findings and full tool results are saved in the log context. If repair also fails, the workflow returns an abstention and logs the error. Citation checks establish that an ID appeared in a tool result; they do **not** establish that the cited record supports a claim. The workflow reuses the existing record checks for unsupported identifiers, dates and amounts, which are also heuristics rather than proof of factual support. The workflow also does not guarantee that the model chooses the correct tool or gets its facts right.

Run an offline smoke test from `project/` without model calls:

```bash
../.venv/bin/python evaluation/run_reliable_c3.py data/dev/cafe_01 --configs C3 --llm scripted --queries Q01 --out /tmp/reliable-cafe-smoke
```

For a local Ollama evaluation, start with a fresh output directory and a development bundle. For example:

```bash
../.venv/bin/python evaluation/run_reliable_c3.py data/dev/cafe_01 --configs C3 --llm openai --model qwen2.5:14b-instruct-32k --queries Q01 Q04 Q08 Q10 --out /tmp/reliable-cafe-qwen14b
```

Set `OPENAI_BASE_URL` to the local Ollama endpoint and use the same context size as the baseline. This command calls the local model. Repeat with the same arguments and directory to resume after a disconnect; do not reuse a baseline output folder. Rerun a reference model under the same workflow before comparing model performance. No live model check has yet been performed for this prototype.
