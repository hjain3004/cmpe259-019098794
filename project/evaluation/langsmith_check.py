"""Check that LangSmith tracing works from this machine: one tiny traced run.

    cd project
    python evaluation/langsmith_check.py

Reads the same environment variables the project uses and never prints the key:

    LANGSMITH_TRACING=true            (the check turns tracing on for itself either way)
    LANGSMITH_API_KEY
    LANGSMITH_ENDPOINT                default https://api.smith.langchain.com
    LANGSMITH_AGENT_ID, LANGSMITH_AGENT_ENVIRONMENT    where the traces go (an agent environment)

It reads one dataset listing to test the key, sends one run named "langsmith_check", and
waits briefly for it to show up. Exit status 0 if the run arrived, 1 for a problem it can
explain, 2 if the setup is incomplete. No model is called.
"""

from __future__ import annotations

import logging
import os
import re
import time

US_ENDPOINT = "https://api.smith.langchain.com"
EU_ENDPOINT = "https://eu.api.smith.langchain.com"
WAIT_SECONDS = 20


class _Collect(logging.Handler):
    """The SDK logs failures of its background sender instead of raising them."""

    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def explain(exc: Exception, endpoint: str) -> str:
    """A plain-language reason for a failed call. Never includes the key."""
    text = re.sub(r"API Key: \S+", "API Key: [hidden]", str(exc))  # the SDK's own errors show a masked key
    region =(f"If your workspace is in the EU region (you sign in at eu.smith.langchain.com), set "
              f"LANGSMITH_ENDPOINT={EU_ENDPOINT} and use a key made there. Keys do not work across regions "
              f"(US {US_ENDPOINT}, EU {EU_ENDPOINT}).")
    if "org-scoped" in text:
        return ("The key belongs to an organisation, not one workspace (403). Set LANGSMITH_WORKSPACE_ID to the "
                "workspace to use, or make a workspace-level key.")
    if "401" in text or exc.__class__.__name__ == "LangSmithAuthError":
        return f"LangSmith rejected the key (401) at {endpoint}. Check LANGSMITH_API_KEY has no stray spaces or quotes. {region}"
    if "403" in text:
        return (f"LangSmith refused the request (403) at {endpoint}. The key may lack permission for this workspace, "
                f"or it belongs to another region. {region}")
    if exc.__class__.__name__ in ("LangSmithConnectionError", "ConnectionError") or "Connection" in text:
        return f"Could not reach {endpoint}. Check the network and LANGSMITH_ENDPOINT. ({exc.__class__.__name__})"
    return f"{exc.__class__.__name__}: {text[:300]}"


def main() -> int:
    try:
        import langsmith as ls
    except ImportError:
        print("The langsmith package is not installed. From project/code: pip install -e '.[agents]'")
        return 2

    key = os.environ.get("LANGSMITH_API_KEY") or os.environ.get("LANGCHAIN_API_KEY")
    endpoint = os.environ.get("LANGSMITH_ENDPOINT") or US_ENDPOINT
    print(f"langsmith package   {ls.__version__}")
    print(f"endpoint            {endpoint}")
    print(f"API key             {'set' if key else 'NOT SET'}")
    print(f"LANGSMITH_TRACING   {os.environ.get('LANGSMITH_TRACING', 'not set')}"
          "  (must be true for evaluation runs and the demo to send traces)")
    if not key:
        print("\nSet LANGSMITH_API_KEY first (a key from smith.langchain.com > Settings > API keys).")
        return 2
    try:
        project, address = ls.address.resolve_destination()
    except Exception as exc:  # half-set LANGSMITH_AGENT_* variables
        print(f"\nThe agent settings are inconsistent: {exc}")
        return 2
    where = (f"agent {address['id']}, environment {address['environment']}" if address
             else f"project {project or 'default'}")
    print(f"traces go to        {where}")
    if not address:
        print("                    (set LANGSMITH_AGENT_ID=cashbooks-assist and LANGSMITH_AGENT_ENVIRONMENT=local "
              "to group them by agent)")

    # Keep the SDK's own log lines (they can carry a masked key) off the screen; failures are reported below.
    collector = _Collect()
    logging.getLogger("langsmith").addHandler(collector)
    client = ls.Client()
    print("\n1. testing the key with a read ...", end=" ", flush=True)
    try:
        next(iter(client.list_datasets(limit=1)), None)
    except Exception as exc:
        print("failed\n   " + explain(exc, endpoint))
        return 1
    print("ok")

    print("2. sending one test run ...", end=" ", flush=True)
    collector.messages.clear()
    try:
        with ls.tracing_context(enabled=True, client=client):
            with ls.trace("langsmith_check", "chain", inputs={"ping": "cashbooks-assist"},
                          tags=["check"], metadata={"purpose": "key and endpoint check"}) as run:
                run.end(outputs={"ok": True})
        run_id = run.id
        client.flush()
    except Exception as exc:
        print("failed\n   " + explain(exc, endpoint))
        return 1
    if collector.messages:
        print("failed\n   " + explain(RuntimeError(collector.messages[0]), endpoint))
        return 1
    print(f"sent (run {run_id})")

    print("3. waiting for it to appear ...", end=" ", flush=True)
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        try:
            client.read_run(run_id)
            print("found")
            print(f"\nOK. Open LangSmith > Tracing, {where}, and look for the run named 'langsmith_check'.")
            return 0
        except Exception:
            time.sleep(2)
    print("not visible yet")
    print(f"\nThe run was accepted but is not readable after {WAIT_SECONDS} s. That can be ordinary delay: look for "
          f"'langsmith_check' under {where} in a minute. If it never appears, rerun this check.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
