"""Samples the resident memory of all Ollama processes once a second.

Uses `ps`, which exists on macOS and Linux. The Ollama server starts a separate
`llama-server` process per loaded model, so both names are summed. macOS prints the full
path (which contains "Ollama.app"), Linux only the process name. The peak is what B1
reports; it is a measurement, never an estimate.
"""

import subprocess
import threading

OLLAMA_PROCESSES = ("ollama", "llama-server")


def ollama_rss_mb() -> float:
    output = subprocess.run(  # noqa: S603 - fixed command, no user input
        ["ps", "-axo", "rss=,comm="],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    total_kb = 0
    for line in output.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2 or not parts[0].isdigit():
            continue
        if any(name in parts[1].lower() for name in OLLAMA_PROCESSES):
            total_kb += int(parts[0])
    return round(total_kb / 1024, 1)


class PeakSampler:
    """Context manager: samples every `interval` seconds, keeps the peak in MB."""

    def __init__(self, interval: float = 1.0) -> None:
        self.interval = interval
        self.peak_mb = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.peak_mb = max(self.peak_mb, ollama_rss_mb())
            self._stop.wait(self.interval)

    def __enter__(self) -> "PeakSampler":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join()
        self.peak_mb = max(self.peak_mb, ollama_rss_mb())
