---
name: "forgeguard-skill-vetting"
description: "Use before adding any outside skill, plugin, hook, MCP server or Claude Code add-on to ForgeGuard-AI or to Sandeep's machine: scan it, read it, pin it, and record the verdict."
---

# Vet an outside skill, plugin or MCP server

Outside add-ons run with the agent's permissions. A skill can steer the agent, a hook runs on every
tool call, and an MCP server adds tools the agent will call. Check each one before it goes in.
Verdicts so far are in `docs/EXTERNAL_TOOLS_REVIEW.md`; read it first and don't re-review what it covers.

## Steps

1. **Get the source, don't run it.** Shallow-clone the repo into an empty scratch folder
   (`git clone --depth 1`). Never `curl ... | sh`, `irm ... | iex`, `npx -y` or a plugin
   marketplace install as the first step. Note the commit hash.
2. **Static scan.** In its own venv (Python 3.12+): `pip install skillspector==2.13.8`, then
   `skillspector scan <folder> --no-llm --recursive --format json`. The score is noisy (it rates some
   official Anthropic plugins "DO_NOT_INSTALL"), so treat every HIGH as a place to read, not a verdict.
3. **Read it.** Every `SKILL.md`, `hooks.json` / hook script, `.mcp.json`, install script and
   `package.json` / `pyproject.toml`. Answer:
   - Licence (SPDX). AGPL: never copy code into this repo. Elastic, PolyForm or "noncommercial":
     research use only, note it.
   - Hooks: which events? A hook on PreToolUse/PostToolUse sees every command and its output.
   - Network: telemetry (on by default?), hosted LLM or OCR calls, cloud sync, analytics keys.
   - What leaves the machine: code, tool output, documents. Manuals must never leave (CLAUDE.md rule 5).
   - Permissions: does it ask for auto-approve, `-g -y` global installs, or settings changes?
   - Agent files inside it (`AGENTS.md`, `CLAUDE.md`) that would steer an agent working in that folder.
4. **Check the project rules.** Reject anything that writes to a PLC/OPC UA/Modbus target, adds a
   non-read-only agent tool (rule 3), sends manuals or plant data to a hosted service, or needs
   more than the light profile allows (rule 6).
5. **Decide and pin.** Adopt / maybe / avoid. If adopted: pin an exact version or commit, install
   project-scoped (not `-g`), turn telemetry off (`DO_NOT_TRACK=1`, `TELEMETRY_DISABLED=1`), and if
   it adds an agent tool, update `configs/tool_manifest.json` in the same commit with a reason.
6. **Record it.** Add a row to `docs/EXTERNAL_TOOLS_REVIEW.md` with the date, commit, licence,
   verdict and the reason in one line. Installing anything still needs Sandeep's OK.

## Never

- Use AI-detector evasion or "humanizer" tools on the thesis or paper (for example Turnitout-Humanizer).
- Add an outside MCP server to this repo's `.mcp.json`. Only the read-only `forgeguard` server lives there.
- Route Claude Code through a third-party model proxy (for example OpenRouter) while working on this repo.
