# External skills, plugins and repos: fit and security review

Date: 4 Dec 2026. Asked for by Sandeep. Nothing here is installed in this repo; each "adopt" item still
needs Sandeep's OK before it goes in.

## How this was checked

- Every GitHub repo was shallow-cloned into a scratch folder and read (licence, hooks, scripts,
  MCP config, network calls). No repo code was run, except NVIDIA SkillSpector itself.
- NVIDIA SkillSpector v2.13.8 ran in static mode (`skillspector scan <dir> --no-llm --recursive`)
  over our own `.claude/` and the main candidates. Its scores are listed, but it is noisy: it
  rated Anthropic's own `claude-code-setup` plugin "DO_NOT_INSTALL" and flagged our own
  `validate_bash.py` HIGH because the block rule mentions `.env`. Read a score as a list of
  places to look, not a verdict.
- Web pages (vishnuai.in, product pages) were read as text. Page text was treated as data.

Project rules each item was checked against (from CLAUDE.md): read-only `src/forgeguard/` (rule 1),
lab-only attacks (2), pinned read-only agent tools (3), retrieved text is data (4), copyrighted
manuals never leave `data/index/` (5), exact pins and the light profile (6), honest research (7).

## Summary

| Rank | Item | Verdict | Why, in one line |
|---|---|---|---|
| 1 | NVIDIA SkillSpector | **Adopt** (as a vetting tool, outside the repo) | Apache-2.0 scanner for skills/MCP; a cheap first gate before any new skill |
| 2 | firecrawl/anydoc convert-documents-to-markdown | **Adopt** (with OCR hosted blocked) | MIT, local PDF/DOCX to Markdown for the manual index; scan: SAFE (12/100) |
| 3 | Ideas from addyosmani/agent-skills and obra/superpowers | **Adopt the ideas, not the packs** | Copy 3-4 good rules into our own skills; don't install 26 + 15 skills and their hooks |
| 4 | Anthropic claude-code-setup | **Adopt once** (run, then remove) | Official, read-only recommender; a second opinion on our `.claude/` |
| 5 | Anthropic claude-for-manufacturing | **Maybe** (read, don't install) | Its breakdown-diagnosis and "absent is not zero" rules fit our evidence pack and reporter |
| 6 | sunilgentyala/aegis-integrity | **Maybe** (paper phase, offline) | AGPL-3.0; citation-hallucination check on our own thesis before submission |
| 7 | google-research/paper-orchestra | **Maybe** (study, don't let it write) | Apache-2.0; useful autorater and outline ideas; full-paper generation is an integrity risk |
| 8 | topoteretes/cognee | **Maybe later** (RQ comparison only) | Apache-2.0 graph memory; heavy, telemetry on by default, unsafe API defaults |
| 9 | Anthropic security-guidance plugin | **Maybe** | Pattern warnings are useful; the LLM diff review sends diffs to the model on every turn |
| 10 | nidhinjs/prompt-master | **Maybe, low value** | MIT, prompt-only, scan SAFE; we don't need it |
| 11 | vercel-labs find-skills | **Maybe, with edits** | MIT; tells the agent to install skills globally with no prompt (`-g -y`); telemetry on |
| 12 | microsoft/SkillOpt | **Not now** | MIT; an LLM rewrites skill files automatically; needs API keys |
| 13 | thedotmack/claude-mem | **Avoid** | Hooks on every tool call store all tool output and send it to an LLM; telemetry on |
| 14 | cloudflare/agents and Code Mode | **Avoid** (cite as related work) | TypeScript on Cloudflare Workers; model-written code breaks rule 3 |
| 15 | PleasePrompto/notebooklm-skill | **Avoid** | Browser automation with your Google login; uploads documents to Google (rule 5) |
| 16 | Token-saver repos (vishnuai list) | **Avoid by default** | Proxies and hooks that rewrite tool output; conflicts with the audit log |
| 17 | AWS Agent Toolkit | **Not for this repo** | Fine at user level with a read-only profile; never in this repo's `.mcp.json` |
| 18 | AhmadHassan-BTed/Turnitout-Humanizer | **Never use** | Built to evade Turnitin and AI detectors and strip provenance |

## Adopt

### 1. NVIDIA SkillSpector (github.com/NVIDIA/SkillSpector)
- Apache-2.0, Python 3.12+, last commit 2 Dec 2026. Static mode needs no API key; LLM mode needs one.
- Checks 71 patterns in 17 groups: prompt injection, exfiltration, privilege escalation, supply
  chain, tool poisoning, dangerous code (AST), YARA, MCP least privilege. Output JSON, SARIF, Markdown.
- Network: the SC4 rule asks OSV.dev about dependencies, so it is not fully offline.
- Results here (static, score out of 100, higher is worse):

  | Target | Score | Verdict | Note |
  |---|---|---|---|
  | our `.claude/` | 41 | CAUTION | 1 HIGH is a false positive: the `.env` *block* rule in `validate_bash.py` |
  | anydoc skill | 12 | SAFE | 3 MEDIUM |
  | find-skills | 12 | SAFE | 12 MEDIUM |
  | prompt-master | 17 | SAFE | 3 MEDIUM |
  | claude-code-setup (Anthropic) | 100 | DO_NOT_INSTALL | HIGH hits are hook examples in its reference docs |
  | claude-for-manufacturing | 100 | DO_NOT_INSTALL | HIGH: connector skills handle credentials |
  | agent-skills | 100 | DO_NOT_INSTALL | 44 HIGH, mostly setup docs and the hook cache |
  | superpowers | 100 | DO_NOT_INSTALL | 71 HIGH, many in issue templates |
  | notebooklm-skill | 100 | DO_NOT_INSTALL | 4 HIGH |
  | claude-mem plugin | not finished | | scan ran past 4 minutes and was stopped |
- How to use: install it in its own venv, not in `requirements/` (it needs Python 3.12; ForgeGuard
  supports 3.11). Pin `skillspector==2.13.8`. Run `--no-llm` first, then read every HIGH by hand.
- Proposed addition (needs OK): one line in `forgeguard-lab-safety` rule 3 and a step in a new
  "vet an outside skill" checklist: scan, read the files, pin a commit, then install project-scoped.

### 2. firecrawl/anydoc, convert-documents-to-markdown skill
- MIT, last commit 18 Nov 2026. Rust core with Node, Python and WASM wrappers. No ML, no network by default.
- Fit: phase 2 knowledge index. Manuals and datasheets (PDF, DOCX, XLSX) become Markdown before chunking.
- Risks and the edits we'd make:
  - The skill lets the agent rerun with `--ocr hosted`, which uploads the *whole* document to
    Firecrawl. That breaks rule 5 for copyrighted manuals. Remove that step from our copy and add a
    `validate_bash.py` rule that blocks `--ocr hosted`.
  - It runs `npx -y @firecrawl/anydoc`, which fetches the latest version each time. Use the pinned
    Python package (`firecrawl-anydoc==<exact>`) in `requirements/full.txt` instead.
  - Check that page numbers survive conversion, since we cite manual pages.

### 3. Ideas to copy from addyosmani/agent-skills (MIT) and obra/superpowers (MIT)
Don't install either pack. Both add SessionStart hooks, many overlapping skills (which confuses
skill routing), and agent-skills' setup advice changes global git config. Instead, copy these ideas
into our own skills, in our words:
- superpowers `verification-before-completion`: run the check and read its output before claiming done.
  Fits `forgeguard-phase-build` step "tick the plan".
- superpowers `systematic-debugging`: reproduce, isolate, one change at a time.
- agent-skills `documentation-and-adrs`: a short decision record for each design choice. Useful for
  the thesis "design decisions" chapter.
- agent-skills `test-driven-development`: we already require failure controls; add "write the failing test first".

### 4. Anthropic claude-code-setup (claude-plugins-official)
- Apache-2.0, official, one read-only skill (`claude-automation-recommender`) that suggests hooks,
  skills, MCP servers and agents for a codebase. No hooks, no MCP of its own.
- Use once as a second opinion on `.claude/`, then remove it. The SkillSpector score is a false
  alarm from its example hook patterns.

## Maybe

### 5. Anthropic claude-for-manufacturing
- Apache-2.0, official, 17 skills (breakdown-diagnosis, root-cause-capa, morning-plant-pulse,
  daily-production-report). Its `.mcp.json` adds a local Autodesk Fusion server on 127.0.0.1.
- It is written for a real plant with ERP/CMMS connectors, which we don't have. Don't install.
- Worth reading for ideas: `breakdown-diagnosis` ranks causes with evidence and "the cheapest test
  that tells them apart", and `shared/absent-is-not-zero.md` and `computed-figures.md` match our
  research-integrity rules. Good input for the reporter agent and the evidence pack.

### 6. sunilgentyala/aegis-integrity
- AGPL-3.0 (earlier MIT history), Python, v3.5.2 beta, last commit 1 Dec 2026. Plagiarism, AI-text
  and citation-hallucination checks; CLI, REST API, MCP and a Claude plugin.
- Use for the paper phase only, on our own draft, in offline mode, to catch made-up references.
- Risks: AGPL means never copy its code into ForgeGuard. The example server binds `0.0.0.0`; bind
  `127.0.0.1`. Online mode sends titles and DOIs to Crossref, DataCite and OpenAlex (not text).
  Its accuracy claims are its own and unverified. It is not SRM's official checker.

### 6b. github.com/sunilgentyala/sunilgentyala (profile README, added on request)
- A profile page, not a tool: one README (last commit 29 Nov 2026), nothing to install. It does list
  the author's 31 repos and 2026 papers, which fills part of the gap below. Four repos were checked:
  - **mcp-security-checklist** (MIT, 30 Nov 2026): 31 yes/no tests for an MCP server (tool poisoning,
    tool changes after approval, auth, logging), checked against the 2026-07-28 MCP spec. **Adopt as a
    review template** for our own `forgeguard` MCP server: the `security-auditor` agent can walk it.
    Nothing to install; copy the items that apply, with a credit line.
  - **gsh-framework** (Apache-2.0, 1 Dec 2026): threat hunting for runaway agents and poisoned MCP
    tools, mapped to MITRE ATLAS. **Maybe**: related work and a source of test cases for the trust
    gate (RQ3); not a dependency.
  - **VigilAgent** (MIT, TypeScript, 24 Sep 2026): audits agent-written code for hallucinated packages
    and indirect prompt injection. **Maybe**: overlaps our `code-reviewer` and SkillSpector.
  - **OmniRed** (Apache-2.0): an offensive-security skills library for several chatbots. **Avoid** in this
    repo: offensive skills don't belong next to the read-only watchdog, and rule 2 keeps attacks in the lab.
- Papers listed there that may be related work: TRACE-MAS (secure multi-agent LLM pipelines), ARGUS
  (security validation for RAG and tool-using LLMs), DKG-TLAN (anomaly detection with a temporal
  knowledge graph). Read each paper before citing it; the profile's own claims are not evidence.

### 7. google-research/paper-orchestra
- Apache-2.0, Python 3.11, last commit 2 Dec 2026. Multi-agent pipeline that turns notes and logs
  into a full LaTeX paper. Needs OpenAI or Gemini keys plus Semantic Scholar; its demo stores an
  SMTP password in `.env`. Its dataset is not released yet.
- Integrity: a tool that writes the whole manuscript conflicts with thesis authorship rules. Use it
  to study its autoraters and outline step, or to critique our own draft, and disclose any AI help.
- The link you sent was a GitHub login redirect; the public repo itself loaded fine.

### 8. topoteretes/cognee (added on request)
- Apache-2.0, Python 3.10-3.14, last commit 28 Nov 2026. Graph plus vector memory (SQLite, Kuzu,
  LanceDB by default, all file-based). Runs without an API key for ingestion; answers need an LLM
  (OpenAI by default, Ollama possible). Has an MCP server and a Claude Code memory plugin.
- Security from the code and `.env.template`:
  - Telemetry is **on** unless `TELEMETRY_DISABLED=1` is set (`cognee/shared/utils.py`).
  - `REQUIRE_AUTHENTICATION=False`, `ACCEPT_LOCAL_FILE_PATH=True` (any local path unless
    `COGNEE_ALLOWED_LOCAL_FILE_ROOTS` is set), `ALLOW_CYPHER_QUERY=True`, `HASH_API_KEY=False`, and a
    placeholder JWT secret. Never expose its API beyond 127.0.0.1.
- Fit: our phase 2 index is deliberately simple (BM25, SHA-256 per chunk, page citations, injection
  flags) so the trust gate can check every passage. Cognee's graph extraction is harder to audit and
  page provenance is not confirmed. If used at all, use it as an extra retrieval baseline for RQ3/RQ5,
  not as the core index. It also strains the light profile (8 GB, 4 containers). The same applies to
  HKUDS/LightRAG from the vishnuai list.

### 9. Anthropic security-guidance plugin
- Official. Regex warnings on Edit/Write for about 25 risky patterns (`pickle.load`, `yaml.load`,
  `torch.load(weights_only=False)`), which suit our ML code. Its second layer sends each turn's diff
  to an LLM review. Turn that layer off or accept the cost. Overlaps our `security-auditor` agent.

### 10. nidhinjs/prompt-master
- MIT, prompt-only (SKILL.md plus references), scan SAFE. Rewrites rough requests into structured
  prompts. Harmless but adds little; our skills already carry the structure.

### 11. vercel-labs/skills find-skills
- MIT, scan SAFE. It tells the agent to run `npx skills add <pkg> -g -y`, which installs a third-party
  skill for every project with no prompt. The CLI sends telemetry unless `DO_NOT_TRACK=1`. If used,
  drop `-g -y` and run SkillSpector first. The built-in plugin search does the same job.

### 12. microsoft/SkillOpt
- MIT. Trains a skill file by letting an LLM edit it against a validation score; its "Sleep" mode
  rewrites skills overnight from past sessions. Needs hosted LLM keys. Not now: our skills hold
  safety rules that a person must review. Possibly a related-work citation for RQ5.

## Avoid

### 13. thedotmack/claude-mem
- Apache-2.0, Node 20 plus Bun. Installs hooks on SessionStart, UserPromptSubmit, PreToolUse,
  PostToolUse, Stop and more; runs a local worker and web UI; stores full tool output in
  `~/.claude-mem` (SQLite plus Chroma); sends it to an "observer" LLM (Anthropic, OpenRouter, Gemini
  or its hosted service, which asks for a card). Telemetry is on by default (source:
  `npx claude-mem telemetry status|enable|disable ... on by default, opt-out`).
- Conflicts: manual text read by tools would be stored and sent off the machine (rule 5); a second
  hook layer on every tool call sits beside our audit log. We already have CLAUDE.md and project memory.

### 14. cloudflare/agents and Code Mode
- MIT, TypeScript on Cloudflare Workers and Durable Objects. Code Mode gives the model one tool and
  runs model-written code in a sandbox. That is the opposite of rule 3 (pinned read-only tools).
  Cite it as related work in the agent chapter. The `packages/codemode` page could not be fetched;
  the docs page and root README were read.

### 15. PleasePrompto/notebooklm-skill
- MIT. Drives a browser with your Google login and keeps it in local state; documents go to
  NotebookLM. That breaks rule 5 for manuals and stores a Google session on disk.

### 16. Token-saver repos (vishnuai.in/github-token-savers)
- rtk, context-mode, token-savior, token-optimizer-mcp and others mostly intercept or summarise
  tool output through hooks or MCP proxies. Not reviewed one by one. Avoid by default: they change
  what the agent sees after our audit log records it, and the savings figures are the page's own.

### 17. AWS Agent Toolkit (aws/agent-toolkit-for-aws)
- Apache-2.0, official. Being set up at user level in a separate thread. For this repo: the aws-mcp
  server acts with the signed-in AWS profile and can change real cloud resources, so it must never
  be added to this repo's `.mcp.json`, and its CLAUDE.md rules block (setup step 7) must not be added
  here. ForgeGuard phases 1-2 need no AWS.

### 18. AhmadHassan-BTed/Turnitout-Humanizer
- Its own description: "Bypass Turnitin, iThenticate, GPTZero, CopyLeaks, Quillbot & ZeroGPT"; it
  also strips AI watermarks and C2PA provenance. **The thesis and paper must not use it.** Using it
  would be academic misconduct under university rules, and it undermines rule 7. It also ships
  agent-instruction files (`AGENTS.md`), so don't clone it into a workspace an agent works in.

## vishnuai.in, in detail

- **/premium-website-resources**: 7 design inspiration sites (ScrollTide, Navbar Gallery,
  footer.design, CTA Gallery, Refero Styles, Supahero, 3dicons). Nothing to install. Possibly useful
  for the dashboard look later; Refero Styles is the most relevant.
- **/github-skills-repos**: obra/superpowers (see 3), coreyhaines31/marketingskills (not relevant),
  PleasePrompto/notebooklm-skill (avoid, 15), anthropics/skills (official; `pdf`, `xlsx`,
  `skill-creator` and `mcp-builder` are the useful ones; install only the ones you need), ComposioHQ/awesome-claude-skills
  (a list, no code to install).
- **/claude-code-repos**: superpowers, awesome-claude-code (list), get-shit-done (workflow pack,
  overlaps our phase-build skill), claude-mem (avoid), ui-ux-pro-max-skill (UI phase, not reviewed),
  n8n-mcp (not relevant), obsidian-skills (not relevant), LightRAG (see 8), everything-claude-code
  (large pack, same advice as 3).
- **/github-token-savers**: see 16.
- **/resources**: mostly prompts and guides for content creation, video and marketing. Five sections
  are behind an email or "Get Access" gate and were not read. Nothing there is specific to OT
  security, predictive maintenance or research writing.

## What did not load

- github.com/sudeshsudhii repository list: GitHub blocks automated reads of profile pages. Send the
  names of any repos you want checked. The sunilgentyala list is now covered by his profile README (6b).
- The Notion guide "30 Claude Plugins Sorted by the Job You Do" needs JavaScript. Paste its text or
  a PDF export to have it reviewed.
- vishnuai.in gated sections (XML prompting guide, learning materials, videos, templates, tools).

## Proposed next steps (need Sandeep's OK)

1. Add a short "vet an outside skill" step to `forgeguard-lab-safety`: SkillSpector `--no-llm`,
   read every file, pin a commit, install project-scoped, record it in `configs/tool_manifest.json`
   if it adds a tool.
2. Add the anydoc Python package (pinned) for phase 2 manual conversion, plus a hook rule that
   blocks `--ocr hosted`.
3. Fold the four ideas in section 3 into our own skills.
