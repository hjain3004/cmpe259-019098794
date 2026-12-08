# Draft sections for the project README

## Running the final artifacts

### Setup

Python 3.11 or newer. The virtual environment sits at the repository root; after creating it, every
command below is run from the `project/` folder.

```bash
python3 -m venv .venv
```

```bash
cd project
```

```bash
../.venv/bin/pip install -e "code[dev,claude]"
```

Optional extras:

| Extra | Needed for |
| --- | --- |
| `rag` | C5, hybrid search with reranking. Downloads two small open models from Hugging Face on first use. |
| `graph` | C6, the verified workflow (LangGraph). |
| `local` | Running a local model through an OpenAI-compatible server (`docs/local_model.md`). |

```bash
../.venv/bin/pip install -e "code[dev,claude,rag,graph,local]"
```

### API key

Put the key in `project/code/.env`, which git ignores. Never commit it.

```
ANTHROPIC_API_KEY=your-key-here
```

The model under test is `claude-haiku-5-5`. Commands with `--llm claude`, and the demo in live mode, are
billed to that key. Commands marked *offline* need no key.

### Demo

*Offline*, with scripted answers, at <http://127.0.0.1:8765>:

```bash
../.venv/bin/python demo/serve.py --mode rehearsal --port 8765
```

Live answers, at <http://127.0.0.1:8767>:

```bash
../.venv/bin/python demo/serve.py --mode live --port 8767
```

C2, C3 and C6 need extracted records (next section).

### Extracted records

C2, C3 and C6 read `<bundle>/extracted.sqlite`, which is not kept in git. Build it once per bundle:

```bash
../.venv/bin/python evaluation/extract_bundle.py data/dev/cafe_01 --llm claude
```

`--llm reference` builds it *offline* from the bundle's field files, for checking the code only. It
**overwrites** `extracted.sqlite`, and runs made on it are not comparable with reported results.

### Tests (offline)

```bash
cd code && ../../.venv/bin/python -m pytest -q
```

### Evaluation

Each run writes a new folder under `evaluation/results/`. `evaluation/results/INDEX.md` says which folder
backs each reported number.

Offline dry run of the harness, written outside the repository:

```bash
../.venv/bin/python evaluation/run_eval.py data/dev/cafe_01 --configs C1 C3 --llm scripted --out /tmp/cashbooks-dry-run
```

Development runs:

```bash
../.venv/bin/python evaluation/run_eval.py data/dev/cafe_01 --configs C0 C1 C2 C3 C4 --llm claude
```

```bash
../.venv/bin/python evaluation/run_eval.py data/dev/plumbing_01 --configs C0 C1 C2 C3 C4 --llm claude
```

Held-out set. It is frozen: do not use it while changing code or prompts.

```bash
../.venv/bin/python evaluation/run_eval.py data/test/landscaping_01 --configs C0 C1 C2 C3 C4 --llm claude
```

Safety suites, core then red-team:

```bash
../.venv/bin/python evaluation/run_safety.py --configs C0 C1 C2 C3 C4 --llm claude
```

```bash
../.venv/bin/python evaluation/run_safety.py --configs C0 C1 C2 C3 C4 --llm claude --safety-file evaluation/safety_quorum.yaml
```

Multi-turn challenge set (café). For another bundle, pass its own `--queries-file` and `--gold-file`.

```bash
../.venv/bin/python evaluation/run_challenge.py data/dev/cafe_01 --configs C3 --llm claude
```

Nonexistent-entity probes:

```bash
../.venv/bin/python evaluation/run_probes.py data/dev/cafe_01 --configs C3 C6 --llm claude
```

Paired statistics (*offline*). `stats.py` writes `stats.md` into the run folder it is given, so point it at
your own new run, not at a reported one:

```bash
../.venv/bin/python evaluation/stats.py evaluation/results/YOUR_RUN_FOLDER
```

Lecture metrics (*offline*, from saved runs). Without `--out` this rewrites `evaluation/results/final/`:

```bash
../.venv/bin/python evaluation/lecture_metrics.py --out /tmp/cashbooks-lecture-metrics
```

### Notebooks

Each notebook clones this repository and installs the package when opened in Colab.

| Notebook | Open | What it does |
| --- | --- | --- |
| `notebooks/01_quickstart_walkthrough.ipynb` | [Open in Colab](https://colab.research.google.com/github/hjain3004/cmpe259-019098794/blob/main/project/notebooks/01_quickstart_walkthrough.ipynb) | No key. Loads the café bundle, calls the tools, checks a quote, and runs C3 and C6 with a scripted model. |
| `notebooks/02_results_and_analysis.ipynb` | [Open in Colab](https://colab.research.google.com/github/hjain3004/cmpe259-019098794/blob/main/project/notebooks/02_results_and_analysis.ipynb) | No key. Tables, charts and paired statistics from the saved evaluation runs. |
| `notebooks/03_run_live_evaluation.ipynb` | [Open in Colab](https://colab.research.google.com/github/hjain3004/cmpe259-019098794/blob/main/project/notebooks/03_run_live_evaluation.ipynb) | Optional and paid. Runs C3 on two café questions with an Anthropic key from Colab secrets; skipped without one. |
| `notebooks/qwen_colab.ipynb` | [Open in Colab](https://colab.research.google.com/github/hjain3004/cmpe259-019098794/blob/main/project/notebooks/qwen_colab.ipynb) | No key, needs a T4 GPU. Runs C0 and C3 with a small open model; exploratory. |

Executed copies: `notebooks/01_quickstart_walkthrough.pdf` and `notebooks/02_results_and_analysis.pdf`.

### Walkthrough notebook (offline)

`notebooks/CashBooks_walkthrough.ipynb` loads the café bundle, calls the tools, checks a quote, runs C3
with a scripted model and shows the saved results. `notebooks/CashBooks_walkthrough.pdf` is the executed
copy.

```bash
../.venv/bin/pip install nbconvert ipykernel
```

```bash
../.venv/bin/python -m jupyter nbconvert --to notebook --execute --inplace notebooks/CashBooks_walkthrough.ipynb
```

### External data

- SROIE (ICDAR 2019 scanned receipts): <https://rrc.cvc.uab.es/?ch=13>. Used only for the header-extraction
  check on real documents. The copy used came from <https://github.com/zzzDavid/ICDAR-2019-SROIE> and is
  kept in `data/real/`, which git ignores.
- All end-to-end bundles are synthetic and generated by `data/generator/`.
