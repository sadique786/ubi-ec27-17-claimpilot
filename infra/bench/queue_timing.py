#!/usr/bin/env python3
"""AC-05: how long the queue filters take, from the API's own log. Standard library only.

    export QUEUE_TIMING_PASSWORD=...     # handler1; SEED_HANDLER_PASSWORD in .env.migrate
    python3 infra/bench/queue_timing.py send
    docker compose -f infra/compose.yaml logs --no-log-prefix backend \\
        | python3 infra/bench/queue_timing.py report --claims 10000 --machine "MacBook Air M4"

`send` calls GET /claims with every subset of the filters, in every sort order, and names
each request in X-Request-ID. `report` finds those requests in the backend's log and
prints a Markdown report with the durations that the API measured. It refuses to report on
a run with missing or failed requests. Only GET requests are sent, apart from the login.
"""

import argparse
import itertools
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

LIMIT_MS = 2000
REPEATS = 5
# One value per filter; each matches many claims of the generated data.
FILTERS = {
    "queue": "STANDARD",
    "route": "STANDARD",
    "status": "NEW",
    "loss_type": "collision",
    "cover_type": "COMP",
    "q": "CLM-00",
}
SORTS = ("newest", "due_soonest", "highest_score")
REQUEST_ID = re.compile(r"^queue-timing-(\d+)-(\d+)-(\d+)$")


def all_cases() -> list[dict[str, str]]:
    """64 subsets of the six filters times three sort orders, and page 100 with 100 claims."""
    subsets = [
        dict(chosen)
        for size in range(len(FILTERS) + 1)
        for chosen in itertools.combinations(FILTERS.items(), size)
    ]
    cases = [{**subset, "sort": sort} for subset in subsets for sort in SORTS]
    return [*cases, {"sort": "newest", "page": "100", "size": "100"}]


def _get(url: str, headers: dict[str, str]) -> dict:
    request = urllib.request.Request(url, headers=headers)  # noqa: S310 - http(s) only, checked
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return json.load(response)


def send(base_url: str) -> None:
    if not base_url.startswith(("http://", "https://")):
        raise SystemExit("--url must start with http:// or https://")
    password = os.environ.get("QUEUE_TIMING_PASSWORD")
    if not password:
        raise SystemExit("Set QUEUE_TIMING_PASSWORD (SEED_HANDLER_PASSWORD in .env.migrate)")
    form = urllib.parse.urlencode({"username": "handler1", "password": password}).encode()
    login = urllib.request.Request(f"{base_url}/api/v1/auth/token", data=form)  # noqa: S310
    with urllib.request.urlopen(login, timeout=60) as response:  # noqa: S310
        token = json.load(response)["access_token"]

    headers = {"Authorization": f"Bearer {token}"}
    claims = f"{base_url}/api/v1/claims"
    print(f"{_get(claims, headers)['total']} claims in the queue")
    run, cases = int(time.time()), all_cases()
    for repeat in range(REPEATS):
        for number, case in enumerate(cases):
            query = urllib.parse.urlencode(case)
            _get(
                f"{claims}?{query}",
                {**headers, "X-Request-ID": f"queue-timing-{run}-{number}-{repeat}"},
            )
    print(f"Sent {len(cases)} different requests, {REPEATS} times each. Now run `report`.")


def durations(log_lines) -> dict[int, list[float]]:
    """Milliseconds per case number for the newest run in the log."""
    runs: dict[int, dict[int, list[float]]] = {}
    failed = set()
    for line in log_lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get("logger") != "backend.requests":
            continue
        match = REQUEST_ID.match(entry.get("request_id") or "")
        if match:
            run, case = int(match[1]), int(match[2])
            runs.setdefault(run, {}).setdefault(case, []).append(entry["duration_ms"])
            if entry["status"] != 200:
                failed.add(run)
    if not runs:
        raise SystemExit("No timing requests in this log. Run `send` first.")
    newest = max(runs)
    found = runs[newest]
    expected = len(all_cases())
    if newest in failed or len(found) != expected or {len(v) for v in found.values()} != {REPEATS}:
        raise SystemExit("The newest run is incomplete or has failed requests; run `send` again.")
    return found


def _percentile_95(values: list[float]) -> float:
    return statistics.quantiles(values, n=20, method="inclusive")[-1]


def report(log_lines, machine: str, claims: int) -> str:
    cases, found = all_cases(), durations(log_lines)
    everything = [value for values in found.values() for value in values]
    slowest = max(everything)

    def row(label: str, numbers: list[int]) -> str:
        values = [value for number in numbers for value in found[number]]
        return (
            f"| {label} | {len(values)} | {statistics.median(values):.0f} |"
            f" {_percentile_95(values):.0f} | {max(values):.0f} |"
        )

    def filters_in(case: dict) -> set[str]:
        return set(case) & set(FILTERS)

    numbered = list(enumerate(cases))
    rows = [
        row("no filter", [n for n, c in numbered if not filters_in(c) and "page" not in c]),
        *(
            row(f"`{name}` alone", [n for n, c in numbered if filters_in(c) == {name}])
            for name in FILTERS
        ),
        *(
            row(f"{size} filters", [n for n, c in numbered if len(filters_in(c)) == size])
            for size in range(2, len(FILTERS) + 1)
        ),
        *(row(f"sorted by `{s}`", [n for n, c in numbered if c["sort"] == s]) for s in SORTS),
        row("100th page of 100 claims", [len(cases) - 1]),
        row("**all requests**", list(found)),
    ]
    verdict = "met" if slowest < LIMIT_MS else "NOT met"
    return "\n".join(
        [
            "# Queue timing (AC-05)",
            "",
            f"- **Result:** the {LIMIT_MS / 1000:.0f} second limit is **{verdict}**."
            f" The slowest of {len(everything)} requests took {slowest:.0f} ms.",
            f"- **Machine:** {machine}",
            f"- **Data:** {claims:,} claims",
            "- **Measured by:** the API's own request log (`duration_ms`), so network and"
            " browser time are not included.",
            f"- **Requests:** {len(cases)} different ones, {REPEATS} times each, one after"
            " another: every subset of the six filters in every sort order, and page 100 with"
            " 100 claims.",
            "",
            "| Requests | Count | Median ms | 95th percentile ms | Slowest ms |",
            "|---|---|---|---|---|",
            *rows,
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Queue timing for AC-05")
    commands = parser.add_subparsers(dest="command", required=True)
    sending = commands.add_parser("send", help="send the requests")
    sending.add_argument("--url", default="http://127.0.0.1:8080")
    reporting = commands.add_parser("report", help="read the backend log from standard input")
    reporting.add_argument("--machine", required=True, help="the hardware it ran on")
    reporting.add_argument("--claims", type=int, required=True, help="the number `send` printed")
    args = parser.parse_args()
    if args.command == "send":
        try:
            send(args.url.rstrip("/"))
        except urllib.error.URLError as error:
            raise SystemExit(f"Request failed: {error}") from None
    else:
        print(report(sys.stdin, args.machine, args.claims))


if __name__ == "__main__":
    main()
