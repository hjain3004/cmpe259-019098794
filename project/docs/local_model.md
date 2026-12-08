# Qwen evaluation on Colab

Push the new evaluation code to GitHub before opening `notebooks/qwen_colab.ipynb`; the notebook clones that repository and cannot see local changes. Select a Colab T4 GPU runtime and run the cells in order. Free sessions can disconnect, and the 32,768-token context may put pressure on available GPU and system memory.

The notebook installs Ollama, starts its server, pulls `qwen2.5:7b-instruct`, and creates `qwen2.5:7b-instruct-32k` with `PARAMETER num_ctx 32768`. It clones the repository and installs `project/code[local]`. The endpoint uses `OPENAI_BASE_URL=http://127.0.0.1:11434/v1`, `OPENAI_API_KEY=ollama`, and `LLM_MODEL=qwen2.5:7b-instruct-32k`.

Choose the Drive option in the notebook to keep the run folder across disconnects. The smoke test runs C0 and C3 on Q04 of `data/dev/cafe_01`. Check its output before the held-out run. Both runs need the bundle's `extracted.sqlite` and are skipped with a message if it is missing from the clone. The held-out run uses C0 and C3 with prompt `answer_system_v2` and writes into a folder containing `qwen2.5-7b`. The last cell zips it for download.

To resume after a disconnect, repeat the setup with the same extraction database, then use the same Drive output folder and arguments. The runner skips saved turns and reconstructs the earlier conversation from the log. It checks input hashes and refuses incompatible or malformed logs. An error response is a completed logged turn; inspect `notes` before interpreting results. A run without Drive can be lost when the runtime is reset.

## Rescore and compare on the Mac

Unzip the downloaded folder into a new location, for example `project/evaluation/results/qwen2.5-7b-landscaping/`. From `project/`, with the same held-out bundle and extracted database available, run:

```bash
../.venv/bin/python evaluation/rescore.py evaluation/results/qwen2.5-7b-landscaping data/test/landscaping_01
../.venv/bin/python evaluation/stats.py evaluation/results/qwen2.5-7b-landscaping/rescored
```

`rescore.py` writes a `rescored/` directory and `stats.py` writes `stats.md` there. They make no model calls. Rescore a **copy** of the reference run if the equivalent rescoring policy is needed, so historical results stay untouched. Compare per-configuration pass rates, denominators, and other metrics in the two `summary.json` or `summary.md` files, using identical query sets, bundle, extraction and scoring policy. Compare `stats.md` files for within-model configuration differences. Do not pass both model runs together to `stats.py`: it treats them as repeated runs of the same configurations, not as a model comparison. Differences in this small held-out set are descriptive; report the sample sizes.
