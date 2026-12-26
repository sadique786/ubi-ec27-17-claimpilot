# Ollama on macOS (native)

ClaimPilot's local model runs in Ollama on the Mac itself, not in Docker, so it can use the Apple GPU ([ADR-005](../adr/ADR-005-local-models.md)). The containers reach it at `http://host.docker.internal:11434`. Document search and the agent need it; the claims queue, the claim screens and the dashboard work without it.

## 1. Install a pinned version

ClaimPilot is measured with **Ollama 0.40.25**. Download it from the official GitHub release and check the checksum before opening it:

```bash
cd ~/Downloads
curl -fLO https://github.com/ollama/ollama/releases/download/v0.40.25/Ollama-darwin.zip
echo "f5aef5fd69ab8da5d075bff558caaae58f663cc10894e7ca1f5ce854aa765c2d  Ollama-darwin.zip" | shasum -a 256 -c
```

`Ollama-darwin.zip: OK` means the file is the published one. Unzip it, move **Ollama.app** to Applications, open it once and allow it to install the `ollama` command-line tool. Check that this prints 0.40.25:

```bash
ollama --version
```

The app can update itself. B1 records the Ollama version in every result, so an update is visible, but avoid updating in the middle of a benchmark. The 8 GB workflow pins the same version, so results from both machines can be compared; change both together.

## 2. Settings

Two settings keep memory predictable: one request at a time, and at most two models in memory (one chat model, one embedding model).

```bash
launchctl setenv OLLAMA_NUM_PARALLEL 1
launchctl setenv OLLAMA_MAX_LOADED_MODELS 2
```

These are the environment variables `OLLAMA_NUM_PARALLEL=1` and `OLLAMA_MAX_LOADED_MODELS=2`; `launchctl setenv NAME VALUE` is how macOS sets them for an app. Quit Ollama from the menu bar and open it again so it reads them, then confirm that these print 1 and 2:

```bash
launchctl getenv OLLAMA_NUM_PARALLEL
launchctl getenv OLLAMA_MAX_LOADED_MODELS
```

`launchctl getenv` shows what macOS will hand to apps it starts; Ollama only picks the values up when it is reopened, which is why the restart comes first.

`launchctl setenv` lasts until the next restart of the Mac; run the two lines again after a reboot.

**Security: do not set `OLLAMA_HOST=0.0.0.0`.** Ollama has no authentication. By default it listens on 127.0.0.1 only, so nothing on your Wi-Fi can reach it, and Docker Desktop still forwards `host.docker.internal` to it.

## 3. Pull the models

ClaimPilot uses two models: a chat model (about 2.5 GB), chosen from benchmark B1, and an embedding model for document search (274 MB), chosen after benchmark B2:

```bash
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama pull nomic-embed-text
```

Only to repeat B1 with the two models that were not chosen (about 1.4 GB and 2 GB):

```bash
ollama pull qwen3:1.7b
ollama pull llama3.2:3b
```

Use the full name of the 4B model. The short tag `qwen3:4b` is a different build that always "thinks" and ignores `think: false` ([ADR-005, amendment 1](../adr/ADR-005-local-models.md)). `ollama list` shows ID `0edcdef34593` for the right one and `359d7dd4bcda` for the thinking one. The ID of `nomic-embed-text` is `0a109f422b47`.

Optional, on the 16 GB Mac only, for comparison: `ollama pull qwen3:8b` (about 5 GB).

## 4. Check it

Ollama answers, and only 127.0.0.1 is listening (not `*:11434`):

```bash
curl -s http://127.0.0.1:11434/api/version
lsof -nP -iTCP:11434 -sTCP:LISTEN
```

A container can reach it (with the stack running):

```bash
docker compose -f infra/compose.yaml exec backend python -c \
  "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/version').read())"
```

## 5. Run benchmark B1

From the repository root, with nothing else heavy running:

```bash
MACHINE="MacBook Air M4, 16 GB" ./infra/bench/run-b1.sh
```

One model only:

```bash
MODELS="qwen3:4b-instruct-2507-q4_K_M" MACHINE="MacBook Air M4, 16 GB" ./infra/bench/run-b1.sh
```

With qwen3:8b as well:

```bash
MODELS="qwen3:4b-instruct-2507-q4_K_M qwen3:1.7b llama3.2:3b qwen3:8b" MACHINE="MacBook Air M4, 16 GB" ./infra/bench/run-b1.sh
```

Each model runs the ten B1 claims (a few minutes per model) and is then unloaded. B1 starts only when Ollama holds no model, so each one is measured alone; if a model stays loaded for a minute it stops and names it. Results go to `docs/evidence/b1/macbook-air-m4-16-gb/`: one JSON per model and `report.md`. Running a model again on the same machine overwrites its file, so commit results you want to keep first. These are **16 GB development measurements**; 8 GB evidence comes only from the 8 GB runner.

To measure KV-cache quantisation, quit Ollama, then:
```bash
launchctl setenv OLLAMA_FLASH_ATTENTION 1
launchctl setenv OLLAMA_KV_CACHE_TYPE q8_0
```
reopen Ollama, and run again with `NOTE="kv=q8_0"`. Undo with `launchctl unsetenv` for both.

## 6. Run benchmark B2

B2 compares the two embedding models `all-minilm` (46 MB) and `nomic-embed-text` (274 MB). From the repository root:

```bash
MACHINE="MacBook Air M4, 16 GB" ./infra/bench/run-b2.sh
```

The script pulls both models if they are missing, tests each on the 40 tuning questions and writes two JSON files and `report.md` to `docs/evidence/b2/macbook-air-m4-16-gb/`. Running it again overwrites them. The first run was made in Claude's workspace ([results](../evidence/b2/README.md)), so a run on the Mac is optional.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Ollama is not reachable` | Open the Ollama app; check step 4 |
| Container cannot reach `host.docker.internal` (Mac) | Docker Desktop must be running. Docker Desktop forwards `host.docker.internal` to the Mac's own 127.0.0.1, so Ollama does not need to listen on any other address |
| Very slow first answer | The first call loads the model into memory; B1 records this as load time |
| `ollama stop` unknown | The CLI is older than the app; reinstall the command-line tool from the app |

## Linux hosts (8 GB runner, other Linux machines)

- **Why it differs:** on Linux, `host.docker.internal` (compose maps it to `host-gateway`) is the Docker bridge address, not the host's 127.0.0.1. A container therefore **cannot** reach an Ollama that listens on 127.0.0.1 only.
- **M1.8 is not affected:** benchmark B1 on the 8 GB runner runs on the Linux host itself and calls 127.0.0.1 directly; no container calls Ollama.
- **Future work (M7, to be designed and tested then):** before a container must call Ollama on Linux (the full-stack 8 GB run), Ollama will listen on the Docker bridge address of that machine, never on 0.0.0.0. The bridge address differs between machines and Docker setups; `172.17.0.1` is only the common default, **not** a guaranteed value. Find the real one with `ip -4 addr show docker0` (or `docker network inspect bridge`). This item is recorded in the implementation status.
