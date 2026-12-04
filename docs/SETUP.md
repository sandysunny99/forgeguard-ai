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

## 6. Optional outside tools (vetted 4 Dec 2026)

Verdicts and reasons: `docs/EXTERNAL_TOOLS_REVIEW.md`. Before adding anything else, use the
`forgeguard-skill-vetting` skill. None of these are needed to run ForgeGuard.

| Tool | Use | Install (pinned) | Keep in mind |
|---|---|---|---|
| NVIDIA SkillSpector 2.13.8 (Apache-2.0) | Scan an outside skill before installing it | `python -m venv .venv-ss` then `.venv-ss\Scripts\pip install skillspector==2.13.8` (needs Python 3.12+) | Run `skillspector scan <folder> --no-llm`. Scores are noisy; read each HIGH. |
| anydoc (MIT) | PDF/DOCX manuals to Markdown for the phase 2 index | Pick an exact version and add `firecrawl-anydoc==<version>` to `requirements/full.txt` when 2A.1 starts | Never use `--ocr hosted` (the hook blocks it): it uploads the whole manual. Check page numbers survive. |
| marksentry (MIT) | Alternative to anydoc, pure Python, sanitises files first | Pin a commit when 2A.1 starts | Compare page-number handling with anydoc before choosing. |
| Ollama + local model | LLM for the agent team (2A.4) | ollama.com installer, then `ollama pull qwen3.5:9b` (8 GB+) or `gpt-oss:20b` (16 GB) | Keeps manuals and plant data on the PC. Record the choice in `CLAUDE.local.md`. |
| Anthropic `claude-code-setup` plugin | One-time second opinion on `.claude/` | In Claude Code: `/plugin marketplace add anthropics/claude-plugins-official`, then `/plugin install claude-code-setup@claude-plugins-official` | Read-only. Remove it afterwards. |
| shadcn/ui, Excalidraw (MIT) | Dashboard parts; thesis diagrams | Only when the UI phase needs them | The dashboard stays on 127.0.0.1; never deploy it to Vercel or similar. |

Claude Code usage settings you can try on your PC (put them in `.claude/settings.local.json`
under `"env"`, not in the shared settings): `"CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "80"` compacts
earlier; `"CLAUDE_CODE_DISABLE_1M_CONTEXT": "1"` turns off the 1M context window. Don't route
Claude Code through OpenRouter or other proxies for this repo.

The shared `.claude/settings.json` sets `DO_NOT_TRACK=1`, `DISABLE_TELEMETRY=1` and
`TELEMETRY_DISABLED=1`, which switch off telemetry in tools that honour them (Vercel skills CLI,
cognee and others).

Do not install: claude-mem, token-saver proxies (rtk, context-mode, token-savior,
token-optimizer-mcp and similar), NotebookLM skill, Cloudflare Code Mode, Turnitout-Humanizer.
