# C7: LangChain and LangGraph

C7 explores the official LangChain tool loop and a LangGraph workflow using the same seven read-only tools and response contract as C3. It is intended to be model-agnostic: the configured model supplies the answers and tool calls, while the workflow handles the surrounding steps. Structured output is checked against the existing reply contract. LangChain describes `create_agent` as a configurable model-and-tool loop in its [Python documentation](https://docs.langchain.com/oss/python/langchain/agents).

C3 uses the project's existing tool loop. C6 adds a custom graph around that loop with record checks and a retry. C7 uses the LangChain implementation for the tool loop and LangGraph for the surrounding conversation workflow. It is a separate configuration, not a replacement for C3 or C6; results should be evaluated rather than assumed equivalent.

The LangGraph checkpointer keeps state under a conversation's thread ID. During evaluation, a missing choice produces a `CLARIFY` reply; in the interactive demo, the workflow can interrupt and wait for the owner's clarification. LangGraph documents [checkpointer persistence and thread IDs](https://docs.langchain.com/oss/python/langgraph/persistence) and [interrupt and resume behavior](https://docs.langchain.com/oss/python/langgraph/interrupts).

```mermaid
flowchart TD
    A[Question and conversation state] --> B[Resolve references and ambiguity]
    B -->|Clear| C[LangChain tool loop]
    B -->|Ambiguous in evaluation| D[CLARIFY reply]
    B -->|Ambiguous in demo| E[Interrupt for clarification]
    E -->|Resume with response| B
    C --> F[Validate structured reply]
    F --> G[Return reply and trace]
    D --> G
    G --> H[Save thread state]
```

The diagram describes the intended behavior; the recorded workflow path in each evaluation row is the source for what actually ran. The `InMemorySaver` checkpointer is process-local: it does not survive a restart. On resume, the evaluation rebuilds message history and restores saved focus, list, and clarification state from the log without repeating model calls. Older logs without the saved state use history alone.

## Running

Install the optional dependencies from the repository root:

```bash
cd project/code
../../.venv/bin/python -m pip install -e '.[agents]'
cd ..
```

Offline plumbing check on the cafe development bundle:

```bash
../.venv/bin/python evaluation/c7_parity_check.py
```

To run an evaluation with the local Qwen endpoint, start the server and choose a model already installed there. For example:

```bash
../.venv/bin/python evaluation/run_eval.py data/dev/cafe_01 --llm openai --model qwen2.5:7b-instruct-32k --configs C3 C7 --out evaluation/results/c7-qwen-cafe
```

Set `OPENAI_BASE_URL` to the local endpoint and `OPENAI_API_KEY` to the local placeholder. C3 and C7 need the bundle's `extracted.sqlite`. Use a new output directory for a different model or set of configurations. The notebook includes a separate Qwen section; its results are exploratory.

## Limitations

The current implementation supports the Anthropic and OpenAI-compatible providers; Gemini is not implemented for C7. C7 depends on optional packages and the selected model's support for tool calls and structured replies. A model can still select the wrong tool, give wrong arguments, omit facts, or cite irrelevant evidence. The checkpointer is in memory; older logs without saved checkpoint state can only be reconstructed from displayed history. Workflow traces can include financial information and should be handled accordingly. The evaluation does not execute payments or send messages.
