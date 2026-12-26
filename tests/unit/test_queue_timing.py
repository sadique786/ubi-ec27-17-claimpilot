"""The AC-05 script must not report on a run that is incomplete or had errors."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "infra" / "bench" / "queue_timing.py"
spec = importlib.util.spec_from_file_location("queue_timing", SCRIPT)
queue_timing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(queue_timing)

CASES = len(queue_timing.all_cases())


def log(run: int, duration: float = 10.0, status: int = 200) -> list[str]:
    return [
        json.dumps(
            {
                "logger": "backend.requests",
                "request_id": f"queue-timing-{run}-{case}-{repeat}",
                "status": status,
                "duration_ms": duration,
            }
        )
        for repeat in range(queue_timing.REPEATS)
        for case in range(CASES)
    ]


def test_every_filter_subset_and_sort_is_covered() -> None:
    cases = {tuple(sorted(case.items())) for case in queue_timing.all_cases()}
    assert len(cases) == CASES == 64 * 3 + 1


def test_report_uses_the_newest_run_and_ignores_other_lines() -> None:
    lines = ["not json", '{"message": "start"}', *log(1, 9000.0), *log(2, 20.0)]
    text = queue_timing.report(lines, "test machine", 10_000)
    assert "is **met**" in text
    assert "10,000 claims" in text
    assert f"| **all requests** | {CASES * queue_timing.REPEATS} | 20 | 20 | 20 |" in text


def test_one_slow_request_fails_the_limit() -> None:
    lines = log(1)
    entry = json.loads(lines[7])
    lines[7] = json.dumps({**entry, "duration_ms": 2000.0})
    assert "is **NOT met**" in queue_timing.report(lines, "test machine", 10_000)


@pytest.mark.parametrize(
    "lines",
    [[], log(1)[:-1], log(1, status=500), [*log(1), *log(2)[:3]]],
    ids=["empty", "one missing", "errors", "newest incomplete"],
)
def test_missing_or_failed_requests_give_no_report(lines) -> None:
    with pytest.raises(SystemExit):
        queue_timing.report(lines, "test machine", 10_000)
