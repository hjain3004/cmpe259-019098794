# cmpe259-019098794

Coursework for CMPE 259 Natural Language Processing, San José State University, Fall 2026 (Himanshu Jain).

## Term project: CashBooks Assist

The [project README](project/README.md) covers setup, data, methods and verified results. [Google Drive artifacts](https://drive.google.com/drive/folders/1e0aN_VuJP1MdnpAipJa9QshLY56VLk3q).

Colab: [01 Quickstart (offline)](https://colab.research.google.com/drive/1JmGFgRjm-oAFLeuXoI4Jy1f7Cw_F8DjC), [02 Saved results](https://colab.research.google.com/drive/19Rct12Q7CUQ3lLu4mX2odeGYMtUkKTes), [03 Live evaluation (optional, paid API)](https://colab.research.google.com/drive/10GWbATy7-VICpzcbmihlC0Un6N9VS3ET), [04 Qwen (optional T4 GPU)](https://colab.research.google.com/drive/1dYOm5_fKwD_xZ9xKe8_Kx90Vj6-p5iGR).

## Directory guide

| Folder | Contents |
|---|---|
| [`homework/`](homework/) | Homework assignments, one folder each (`hw1/` … `hw5/`) |
| [`class-activities/`](class-activities/) | In-class activities (`ca1/` … `ca4/`) |
| [`project/`](project/) | Term project: **CashBooks Assist**, a read-only LLM assistant for vendor-bill and payment reconciliation. See [`project/README.md`](project/README.md). |
| [`misc/`](misc/) | Anything that doesn't fit above |

### Project at a glance

| Folder | Contents |
|---|---|
| [`project/proposal/`](project/proposal/) | Submitted proposal |
| [`project/checkins/`](project/checkins/) | Check-in reports |
| [`project/docs/`](project/docs/) | Design plan, decision log, references |
| [`project/code/`](project/code/) | Python package, tests, JSON Schemas |
| [`project/data/`](project/data/) | Synthetic scenario generator and bundles |
| [`project/prompts/`](project/prompts/) | Prompt templates |
| [`project/evaluation/`](project/evaluation/) | Test conversations, runners, results |
| [`project/demo/`](project/demo/) | Demo recording and script |

## Setup

Requires Python 3.11 or newer.

```
python -m venv .venv
source .venv/bin/activate
pip install -e "project/code[dev]"
cd project/code && pytest
```

Project usage, data and credentials are described in [`project/README.md`](project/README.md). No credentials are stored in this repository.
