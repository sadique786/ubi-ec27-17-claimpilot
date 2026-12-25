"""B1 harness end to end against a scripted fake Ollama server (no real model).

The fake answers /api/chat like Ollama: first with tool calls, then with a final JSON
answer. This proves the loop, scoring, timings and report without downloading a model.
"""

import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ai.benchmarks import b1, b1_report, memory, ollama_client
from ai.benchmarks.b1_cases import CASES

TIMINGS = {
    "done_reason": "stop",
    "prompt_eval_count": 300,
    "eval_count": 40,
    "prompt_eval_duration": 200_000_000,
    "eval_duration": 1_000_000_000,
    "load_duration": 0,
    "total_duration": 1_300_000_000,
}


def _reply(messages: list[dict], behaviour: str) -> dict:
    if behaviour == "cut_off":  # a reasoning model that runs into num_predict
        text = "Okay, let's see. The user wants me to"
        return {"message": {"role": "assistant", "content": text}, "done_reason": "length"}
    claim_id = messages[1]["content"].split()[-1].rstrip(".")
    tool_results = [m for m in messages if m["role"] == "tool"]
    if behaviour == "bad_tool" and not tool_results:
        calls = [{"function": {"name": "get_everything", "arguments": {}}}]
        return {"message": {"role": "assistant", "content": "", "tool_calls": calls}}
    if not tool_results:
        calls = [
            {"function": {"name": "get_claim", "arguments": {"claim_id": claim_id}}},
            {"function": {"name": "score_indicators", "arguments": {"claim_id": claim_id}}},
            {"function": {"name": "search_wording", "arguments": {"query": "cover"}}},
        ]
        return {"message": {"role": "assistant", "content": "", "tool_calls": calls}}
    if len(tool_results) == 3:
        claim = json.loads(tool_results[0]["content"])
        if claim.get("policy_no"):
            calls = [
                {"function": {"name": "get_policy", "arguments": {"policy_no": claim["policy_no"]}}}
            ]
            return {"message": {"role": "assistant", "content": "", "tool_calls": calls}}
    if behaviour == "prose":
        return {"message": {"role": "assistant", "content": "It is covered."}}
    answer = {
        "claim_id": claim_id,
        "coverage": "COVERED",
        "cited_clause_ids": ["W-4.1"],
        "next_steps": ["Approve"],
        "risk_flags": [],
    }
    return {"message": {"role": "assistant", "content": json.dumps(answer)}}


@pytest.fixture
def fake_ollama():
    state = {"behaviour": "good", "loaded": False}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep test output quiet
            pass

        def _send(self, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if self.path == "/api/version":
                self._send({"version": "0.0-fake"})
                return
            # /api/tags always lists the model, /api/ps only once a chat has loaded it
            model = {"name": "fake:1b", "size": 2**30, "context_length": 8192, "digest": "ab12"}
            listed = self.path == "/api/tags" or state["loaded"]
            self._send({"models": [model] if listed else []})

        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/api/show":
                self._send({"details": {"quantization_level": "Q4_K_M"}})
                return
            state["loaded"] = True
            assert body["think"] is False and body["stream"] is False
            assert body["options"]["temperature"] == 0
            self._send({**TIMINGS, **_reply(body["messages"], state["behaviour"])})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state["url"] = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()


OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 512}


def test_case_with_correct_tool_use(fake_ollama) -> None:
    case = {
        "claim_id": "CLM-B1-01",
        "expected_coverage": "COVERED",
        "note": "x",
        "required_tools": {"get_claim", "get_policy", "search_wording", "score_indicators"},
    }
    result = b1.run_case(fake_ollama["url"], "fake:1b", OPTIONS, case)
    assert result["outcome"] == "ANSWERED"
    assert result["steps"] == 3
    assert [c["name"] for c in result["tool_calls"]] == [
        "get_claim",
        "score_indicators",
        "search_wording",
        "get_policy",
    ]
    assert all(c["valid"] for c in result["tool_calls"])
    assert result["required_tools_called"] and result["final"]["valid"]
    assert result["coverage_agrees"]


def test_invalid_tool_and_prose_answer_are_counted(fake_ollama) -> None:
    case = {
        "claim_id": "CLM-B1-03",
        "expected_coverage": "NOT_COVERED",
        "note": "x",
        "required_tools": {"get_claim"},
    }
    fake_ollama["behaviour"] = "bad_tool"
    bad = b1.run_case(fake_ollama["url"], "fake:1b", OPTIONS, case)
    assert bad["tool_calls"][0] == {
        "name": "get_everything",
        "arguments": {},
        "valid": False,
        "problem": "unknown tool 'get_everything'",
    }
    fake_ollama["behaviour"] = "prose"
    prose = b1.run_case(fake_ollama["url"], "fake:1b", OPTIONS, case)
    assert prose["final"]["valid"] is False and "not JSON" in prose["final"]["problem"]


def test_reply_cut_off_at_the_token_cap_is_not_called_an_answer(fake_ollama) -> None:
    fake_ollama["behaviour"] = "cut_off"
    result = b1.run_case(fake_ollama["url"], "fake:1b", OPTIONS, CASES[0])
    assert result["outcome"] == "TRUNCATED"
    assert result["final"]["valid"] is False and "not JSON" in result["final"]["problem"]
    step = result["llm_calls"][0]
    assert step["done_reason"] == "length" and step["content"].startswith("Okay")
    summary = b1.summarise([result])
    assert summary["outcomes"]["TRUNCATED"] == 1 and summary["outcomes"]["ANSWERED"] == 0
    assert summary["valid_json_pct"] == 0.0


def test_model_digest_is_none_when_the_model_is_not_listed(fake_ollama) -> None:
    assert ollama_client.model_digest(fake_ollama["url"], "fake:1b") == "ab12"
    assert ollama_client.model_digest(fake_ollama["url"], "other:1b") is None


def test_unreachable_server_is_an_error_not_a_crash() -> None:
    case = {
        "claim_id": "CLM-B1-01",
        "expected_coverage": "COVERED",
        "note": "x",
        "required_tools": {"get_claim"},
    }
    result = b1.run_case("http://127.0.0.1:9", "fake:1b", OPTIONS, case)
    assert result["outcome"] == "ERROR" and result["steps"] == 0


def test_run_waits_for_the_previous_model_to_unload(fake_ollama, monkeypatch) -> None:
    answers = [[{"name": "old:4b"}], [{"name": "old:4b"}], []]
    monkeypatch.setattr(b1.ollama_client, "loaded_models", lambda url: answers.pop(0))
    monkeypatch.setattr(b1.time, "sleep", lambda seconds: None)
    b1.wait_until_unloaded(fake_ollama["url"])
    assert answers == []


def test_run_refuses_to_start_while_another_model_stays_loaded(fake_ollama) -> None:
    fake_ollama["loaded"] = True
    with pytest.raises(SystemExit, match="fake:1b"):
        b1.wait_until_unloaded(fake_ollama["url"], timeout=0)


@pytest.mark.parametrize(
    "ps_output",
    [
        "  51200 ollama\n3788800 llama-server\n  90000 python3\n",
        "  51200 /Applications/Ollama.app/Contents/Resources/ollama\n"
        "3788800 /Applications/Ollama.app/Contents/Resources/llama-server\n"
        "  90000 /usr/bin/python3\n",
    ],
    ids=["linux", "macos"],
)
def test_memory_counts_the_server_and_the_model_process(monkeypatch, ps_output) -> None:
    result = subprocess.CompletedProcess([], 0, stdout=ps_output)
    monkeypatch.setattr(memory.subprocess, "run", lambda *args, **kwargs: result)
    assert memory.ollama_rss_mb() == 3750.0


def test_full_run_writes_results_and_report(fake_ollama, tmp_path) -> None:
    b1.main(
        [
            "--model",
            "fake:1b",
            "--machine",
            "test machine, 1 GB",
            "--ollama-url",
            fake_ollama["url"],
            "--out",
            str(tmp_path),
        ]
    )
    data = json.loads((tmp_path / "b1_fake_1b.json").read_text())
    summary = data["summary"]
    assert summary["valid_tool_call_pct"] == 100.0
    assert summary["valid_json_pct"] == 100.0
    assert summary["outcomes"]["ANSWERED"] == 10
    assert summary["output_tokens_per_s"] == 40.0
    assert data["ollama_version"] == "0.0-fake" and data["model_digest"] == "ab12"
    assert data["ollama_ps"][0]["name"] == "fake:1b" and data["idle_ollama_rss_mb"] >= 0
    assert all(s["done_reason"] == "stop" for c in data["cases"] for s in c["llm_calls"])
    assert data["model_details"]["quantization_level"] == "Q4_K_M"
    markdown = b1_report.render([data])
    assert "### test machine, 1 GB" in markdown
    assert "| fake:1b | Q4_K_M | 100.0% (39) | 100.0% |" in markdown
    assert "meets 90/95" in markdown
