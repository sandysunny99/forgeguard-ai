# Environment setup

Three places to work. Pick by the job, not by habit.

| Where | Use it for | Cost to your PC |
|---|---|---|
| Your PC (light profile) | Writing code, tests, the 4-container lab demo | Low: Python + Docker, under 8 GB RAM |
| GitHub Codespaces (`.devcontainer/`) or a Claude Code cloud session | Same as above when your PC is busy or small | None |
| Kaggle / Colab notebook | Full welding-gun data (5.3 GB), 5-seed runs, the small TCN autoencoder | None |

## 1. Your PC

Needs Python 3.11–3.13, Git and Docker Desktop (or Docker Engine on Linux).

```bash
make setup
. .venv/bin/activate
make test
```

On Windows without `make`: `python -m venv .venv`, `.venv\Scripts\activate`,
`pip install -r requirements/dev.txt`, `pip install -e .`, `pytest -q`.

## 2. The lab

```bash
docker compose up --build                       # mosquitto, replay, hmi, forgeguard
docker compose logs -f forgeguard               # cases appear here and in results/cases.jsonl
docker compose --profile attack run --rm injector attack --url opc.tcp://replay:4840/forgeguard/ --level insider --value 4.6
docker compose --profile full up                # adds dashboard (127.0.0.1:8501), TimescaleDB, Qdrant
forgeguard stop-agents --reason "test"          # kill switch: agents stop, detection keeps running
forgeguard verify-audit
```

Safety: the lab network `fg_lab` is `internal: true`, so lab containers cannot reach the
internet or your LAN, and nothing on it is published. Only the dashboard is published, on
127.0.0.1. Do not change these settings.

Image tags were checked on Docker Hub on 2 Dec 2026: `python:3.12.16-slim`,
`eclipse-mosquitto:2.0.23`, `timescale/timescaledb:2.17.2-pg16`, `qdrant/qdrant:v1.13.0`.
The TimescaleDB and Qdrant tags are older releases that exist; bump them when you start
phase 2. Langfuse self-hosting (v3) needs ClickHouse, Redis and object storage, which is too
heavy for the light profile: use MLflow locally, and Langfuse only if the guide wants it.

## 3. Data you must download in a browser

The cloud session cannot reach Zenodo or IEEE DataPort, so these need you:

1. **Welding guns**: Zenodo record 7655193 (5.3 GB). Put the CSVs in `data/raw/welding_gun/`.
   For the notebook route, upload them to a private Kaggle dataset instead.
2. **Faramondi water HIL**: IEEE DataPort, DOI 10.21227/rbvf-2h90, free IEEE account.
   Put `dataset.zip` in `data/raw/faramondi/`.
3. **Manuals** (ABB GWT C9, one pneumatic cylinder manual, Haas mill, SKF bearing guide):
   keep them in `manuals/` (git-ignored), convert to text, then `forgeguard kb-ingest`.

Then run `python -I scripts/check_dataset.py <file> --time ... --label ...` and follow the
`forgeguard-dataset-check` skill.

## 4. LLM for phase 2

`configs/light.yaml` has `agents.llm: none`, so everything runs without a model. For the
agents, either install Ollama and pull `qwen3.5:9b` (8–16 GB GPU) or `gpt-oss:20b` (16 GB),
or use a hosted API. Do not send real plant data to a hosted API unless its owner agrees.

## 5. Known gaps in the skeleton

- Modbus: pymodbus 3.16 replaced its datastore API with `SimDevice`; the lab's Modbus mirror
  is not written yet. The OPC UA path works.
- `agents/graph.py` nodes are stubs; with `llm: none` the fixed pipeline runs.
- Triage in `forgeguard watch` uses fixed probabilities from the rule baseline until the
  calibrated model is trained (weeks 3–4).
- Zeek + CISA ICSNPP parsers (network write source) are in the full plan, not in compose yet.
