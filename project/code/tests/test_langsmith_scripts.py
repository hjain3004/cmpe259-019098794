"""evaluation/langsmith_sync.py and evaluation/langsmith_check.py, offline: no request leaves the machine."""

from __future__ import annotations

import json
import shutil
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ls = pytest.importorskip("langsmith")

EVALUATION = Path(__file__).resolve().parents[2] / "evaluation"
FOLDER = EVALUATION / "results" / "20261208-100948-landscaping_01-claude-haiku-5-5"
sys.path.insert(0, str(EVALUATION))

import langsmith_check  # noqa: E402
import langsmith_sync  # noqa: E402

pytestmark = pytest.mark.skipif(not (FOLDER / "log.jsonl").is_file(), reason="saved landscaping run required")


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    """No developer settings leak in, and a test that forgets its endpoint cannot reach the real service."""
    import os

    for name in list(os.environ):
        if name.startswith(("LANGSMITH_", "LANGCHAIN_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "http://127.0.0.1:9")  # nothing listens here
    clear = getattr(ls.utils.get_env_var, "cache_clear", None)  # the SDK caches environment lookups
    if clear:
        clear()
    yield
    if clear:
        clear()


def logged(config):
    rows = [json.loads(line) for line in (FOLDER / "log.jsonl").read_text().splitlines()]
    return [r for r in rows if r["configuration"] == config and r["success"] is not None]


@pytest.fixture(scope="module")
def uploads():
    return {u["experiment_metadata"]["configuration"]: u for u in langsmith_sync.build_uploads(FOLDER, ["C3", "C7"])}


def test_one_experiment_per_configuration_named_after_bundle_configuration_and_date(uploads):
    assert [u["experiment_name"] for u in uploads.values()] == ["landscaping_01 C3 2026-12-08",
                                                                 "landscaping_01 C7 2026-12-08"]
    assert {u["dataset_name"] for u in uploads.values()} == {"cashbooks-landscaping_01"}


def test_c3_and_c7_rows_are_the_same_examples(uploads):
    c3, c7 = uploads["C3"]["results"], uploads["C7"]["results"]
    assert len(c3) == len(c7) == 40  # the scored turns only: the setup turn is left out
    assert [r["row_id"] for r in c3] == [r["row_id"] for r in c7]
    assert len({r["row_id"] for r in c3}) == 40
    assert [r["inputs"] for r in c3] == [r["inputs"] for r in c7]
    assert [r["expected_outputs"] for r in c3] == [r["expected_outputs"] for r in c7]


def test_an_example_holds_the_question_the_earlier_turns_and_the_gold_answer(uploads):
    rows = {(r["run_metadata"]["query_id"], r["run_metadata"]["turn_index"]): r for r in uploads["C3"]["results"]}
    first = rows[("Q01", 0)]
    assert first["inputs"] == {"conversation_so_far": [], "question": "What bills are due in the next seven days?"}
    assert first["expected_outputs"] == {
        "expected_answerability": "ANSWER",
        "gold_values": {"bill": "PL-314", "balance": "775.00 USD", "due": "2026-10-01", "second": "RL-215"},
        "gold_evidence": ["inv_PL-314", "inv_RL-215"]}
    follow_up = rows[("Q18", 2)]
    assert follow_up["inputs"]["question"] == "Why?"
    assert [m["role"] for m in follow_up["inputs"]["conversation_so_far"]] == ["user", "user"]
    assert follow_up["expected_outputs"]["expected_answerability"] == "WARN"
    assert follow_up["expected_outputs"]["gold_values"] == {"last4": "5739"}


def test_feedback_is_the_logged_scores(uploads):
    for config, source in (("C3", logged("C3")), ("C7", logged("C7"))):
        for sent, row in zip(uploads[config]["results"], source):
            by_key = {f["key"]: f for f in sent["evaluation_scores"]}
            s = row["scores"]
            assert by_key["success"]["score"] == float(row["success"])
            assert by_key["answer_type"]["score"] == float(s["answerability_ok"])
            assert by_key["parsed"]["score"] == float(s["parsed"])
            if s["values"]:
                assert by_key["values_exact"]["score"] == pytest.approx(sum(s["values"].values()) / len(s["values"]))
            else:
                assert "values_exact" not in by_key
            for key, field in (("citation_recall", "evidence_recall"), ("citation_precision", "evidence_precision")):
                assert (key in by_key) == (s[field] is not None)
            assert sent["run_metadata"]["configuration"] == config
            assert sent["run_metadata"]["input_tokens"] == row["input_tokens"]


def test_summary_scores_match_the_runs_own_summary(uploads):
    summary = json.loads((FOLDER / "summary.json").read_text())["configs"]
    for config, upload in uploads.items():
        got = {s["key"]: s["score"] for s in upload["summary_experiment_scores"]}
        assert got["turn_success_rate"] == pytest.approx(summary[config]["success_rate"])
        assert got["answer_type_accuracy"] == pytest.approx(summary[config]["answer_type_accuracy"])
        assert got["value_accuracy"] == pytest.approx(summary[config]["value_accuracy"], abs=1e-3)  # the summary rounds


def test_row_times_follow_logged_latency_inside_the_experiment_window(uploads):
    for config, upload in uploads.items():
        start = datetime.fromisoformat(upload["experiment_start_time"])
        end = datetime.fromisoformat(upload["experiment_end_time"])
        for sent, row in zip(upload["results"], logged(config)):
            a, b = datetime.fromisoformat(sent["start_time"]), datetime.fromisoformat(sent["end_time"])
            assert start <= a < b <= end
            assert round((b - a).total_seconds() * 1000) == max(row["latency_ms"], 1)


def test_model_errors_are_passed_on_as_run_errors(uploads):
    expected = [r for r in logged("C7") if "llm_error: " in r["notes"]]
    sent = [r for r in uploads["C7"]["results"] if r["error"]]
    assert len(sent) == len(expected) > 0
    assert not any(r["error"] for r in uploads["C3"]["results"])


def test_unknown_configuration_is_refused():
    with pytest.raises(SystemExit, match="C9"):
        langsmith_sync.build_uploads(FOLDER, ["C9"])


def test_a_folder_with_only_a_log_still_syncs(tmp_path):
    folder = tmp_path / "20261208-100948-landscaping_01-claude-haiku-5-5"
    folder.mkdir()
    shutil.copy(FOLDER / "log.jsonl", folder / "log.jsonl")
    (upload,) = langsmith_sync.build_uploads(folder, ["C3"], suffix="again")
    assert upload["experiment_name"] == "landscaping_01 C3 2026-12-08 again"
    assert upload["results"][0]["expected_outputs"]["gold_values"] == {}  # no metadata, so no bundle to read gold from


def test_dry_run_prints_the_plan_and_sends_nothing(monkeypatch, capsys):
    def refuse(*args, **kwargs):
        raise AssertionError("dry run touched the network")

    monkeypatch.setattr(ls.Client, "request_with_retries", refuse)
    assert langsmith_sync.main([str(FOLDER), "--configs", "C3", "C7", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "'landscaping_01 C3 2026-12-08'" in out and "'landscaping_01 C7 2026-12-08'" in out
    assert "40 scored turns" in out and "gold_values" in out and "success=0" in out


def test_upload_posts_each_experiment_to_the_upload_experiment_endpoint(monkeypatch, capsys):
    import requests

    sent = []

    class FakeClient:
        api_url = "https://example.invalid"

        def request_with_retries(self, method, path, **kw):
            sent.append((method, path, kw["json"]))
            response = requests.Response()
            response.status_code = 200
            response._content = json.dumps({"dataset": {"name": kw["json"]["dataset_name"]}}).encode()
            return response

    monkeypatch.setattr(ls, "Client", FakeClient)
    assert langsmith_sync.main([str(FOLDER), "--configs", "C3", "C7"]) == 0
    assert [(m, p) for m, p, _ in sent] == [("POST", "/datasets/upload-experiment")] * 2
    assert [body["experiment_name"] for _, _, body in sent] == ["landscaping_01 C3 2026-12-08",
                                                                 "landscaping_01 C7 2026-12-08"]
    json.dumps(sent)  # every body is plain JSON
    assert "uploaded  landscaping_01 C3" in capsys.readouterr().out


# ---------------------------------------------------------------- the key check


class _Server:
    """A local stand-in for the LangSmith API that answers every request with one status."""

    def __init__(self, status):
        class Handler(BaseHTTPRequestHandler):
            def _answer(self):
                body = b'{"error": "no"}'
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PATCH = _answer

            def log_message(self, *args):
                pass

        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.http.server_port}"

    def close(self):
        self.http.shutdown()


SECRET = "lsv2_pt_THIS_MUST_NEVER_BE_PRINTED"


@pytest.mark.parametrize("status, words", [(401, "rejected the key (401)"), (403, "refused the request (403)")])
def test_key_check_explains_401_and_403_and_names_the_eu_endpoint(monkeypatch, capsys, status, words):
    server = _Server(status)
    try:
        monkeypatch.setenv("LANGSMITH_API_KEY", SECRET)
        monkeypatch.setenv("LANGSMITH_ENDPOINT", server.url)
        monkeypatch.setenv("LANGSMITH_AGENT_ID", "cashbooks-assist")
        monkeypatch.setenv("LANGSMITH_AGENT_ENVIRONMENT", "local")
        assert langsmith_check.main() == 1
    finally:
        server.close()
    captured = capsys.readouterr()
    assert words in captured.out and "https://eu.api.smith.langchain.com" in captured.out
    assert SECRET not in captured.out + captured.err


def test_key_check_needs_a_key(monkeypatch, capsys):
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.delenv("LANGCHAIN_API_KEY", raising=False)
    assert langsmith_check.main() == 2
    assert "NOT SET" in capsys.readouterr().out


def test_key_check_reports_half_set_agent_settings(monkeypatch, capsys):
    monkeypatch.setenv("LANGSMITH_API_KEY", SECRET)
    monkeypatch.setenv("LANGSMITH_AGENT_ID", "cashbooks-assist")
    monkeypatch.delenv("LANGSMITH_AGENT_ENVIRONMENT", raising=False)
    assert langsmith_check.main() == 2
    out = capsys.readouterr().out
    assert "LANGSMITH_AGENT_ENVIRONMENT" in out and SECRET not in out
