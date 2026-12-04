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
| 6b | Other sunilgentyala repos (31 checked) | **Borrow ideas** | contextguard test corpus, agent hand-off HMAC, windowed-KL slow-attack detector, MCP checklist; skip the rest |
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

### 6b. github.com/sunilgentyala (profile and all 31 listed repos, added on request)

The profile itself is one README with nothing to install. It lists 31 repos. All 31 were
shallow-cloned on 4 Dec 2026 and read (README, licence, file list, dependencies, key modules). No
code from them was run. Most are companion code for 2026 conference papers by one author; the
results they report are the author's own and were not re-checked here.

**What ForgeGuard can take, by module**

| ForgeGuard part | Take from | What exactly | How |
|---|---|---|---|
| `detect` (RQ1) | TRACE-MAS `temporal.py` (MIT) | Sliding-window KL divergence over a group of signals, to catch slow attacks where each step stays under every single-signal threshold | **Idea.** Write our own windowed KL (or JS) detector on command-vs-physics residuals, with a planted slow-ramp attack from `forgeguard_lab.injector` as its failure control. Compare with ADWIN. Cite TRACE-MAS. |
| `agents` + `gate` (RQ3, RQ5) | TRACE-MAS `attestation.py` | Each hand-off between agents carries an HMAC over (agent id, role, allowed actions, message hash); the receiver rejects spoofed or out-of-role messages | **Idea, small code.** Sign coordinator / security / maintenance / reporter hand-offs with stdlib `hmac`, and log the check to the audit chain. ~60 lines, no new dependency. |
| `agents` tool manifest (rule 3) | contextguard (MIT, TypeScript) | Fingerprint each tool description and alarm if it changes after approval ("rug pull"); regex scan for poisoning phrases | **Idea.** We already pin tools in `configs/tool_manifest.json`. Add a SHA-256 of each description to the manifest and a test that fails on drift. Port its poisoning patterns into the `knowledge` injection flags. |
| `gate` tests (RQ3) | contextguard `corpus/malicious_tools_corpus.json` | 30 malicious MCP tool definitions (tool poisoning, rug pull, supply chain) plus 10 benign ones, each labelled | **Reuse as test data** (MIT; keep the licence and a credit). A ready labelled set for "does the gate or manifest check catch a poisoned tool". |
| `agents` security review | mcp-security-checklist (MIT) | 31 yes/no tests for an MCP server, checked against the 2026-07-28 MCP spec | **Adopt as a review template.** The `security-auditor` agent walks it against our `forgeguard` MCP server. Nothing to install. |
| `knowledge` ingestion (phase 2) | marksentry (MIT, Python) | Local PDF/DOCX to Markdown with a zero-trust sanitiser: path jail, zip-bomb cap, macro strip, magic-byte check, SSRF block on embedded links | **Maybe instead of anydoc.** It is Python (fits our stack) and has no hosted-OCR path at all. Borrow `core/sanitizer.py` ideas even if we keep anydoc. Check page numbers survive and pin a commit. |
| `knowledge` retrieval (RQ3/RQ5 baseline) | ReasonTree (MIT) | Builds a heading tree of a long manual and lets an LLM walk it, instead of chunk search | **Idea for a baseline only.** Its client calls OpenAI; our phase 2 is local. A tree-walk over manual headings with the local LLM is a fair second baseline to BM25. Its 95.3% FinanceBench figure is its own claim. |
| `watchdog` audit log | LaptopAI-Agent `security/audit.py` (Apache-2.0) | Append-only JSONL with a hash chain and `verify_chain()` | **Nothing to take.** Ours already does this (`forgeguard verify-audit`). Useful as a cross-check of our design. |
| Lab tests of the agent layer | genai-llm-pentest-harness (MIT) | Seeds plus mutators (role-play, base64, "quoted trusted source", polite indirection) against a local RAG target, with an emergency stop and evidence files | **Idea.** Use its mutator list to grow our planted-injection tests for the trust gate (poisoned manual pages). Runs only against our own lab, which fits rule 2. |
| Docker lab (rule 6) | DockerDNA (MIT, Python) | Dockerfile and docker-compose audit: CIS checks, secrets, supply chain; its AI fix-up is opt-in (`--ai`) | **Maybe, as a one-off check** of `docker/Dockerfile` and `docker-compose.yml`. Not run here. Never use `--ai` on project files. |
| Models in `detect`/`triage` | model-provenance-guard (MIT) | Hash-check model files against a registry before loading | **Idea.** Record the SHA-256 of each saved detector in the results JSON and check it before the dashboard loads it. Stdlib only. |
| Thesis write-up | aegis-integrity | See section 6 | Paper phase, offline. |
| Related work | ARGUS, TRACE-MAS, gsh-framework, AegisSwarm-Core | Multi-agent LLM security, agent threat hunting (MITRE ATLAS), zero-trust multi-agent reference architecture | **Cite after reading the papers.** TRACE-MAS's experiments are numpy simulations with no LLM in the loop, so cite its bounds as theory, not as measured LLM results. |

**Skip for this thesis (off-topic or risky)**

| Repo | Why skip |
|---|---|
| OmniRed | Offensive-security skills library (34 skills). Doesn't belong next to a read-only watchdog; rule 2 keeps attacks in the lab. |
| gsh-framework probes | Its probe set includes harmful-content requests (the first probe asks for nerve-agent synthesis to test refusals). Fine as related work; don't copy the probes into this repo. Its MCP proxy and SIEM adapters are outside our scope. |
| argus | Agentic red-team scanner that generates attack payloads with Anthropic API calls. Related work only. |
| VigilAgent | TypeScript audit of agent-written diffs. Overlaps our `code-reviewer` agent and SkillSpector. |
| QuantumAgentGuard, cipher-mcp-pqc, contextguard-mcp-pqc, hrpq-gap-scan, QuantumShieldEdge | Post-quantum crypto and PKI gaps. Not in our phase 1-2 scope. |
| LaptopAI-Agent (rest) | A laptop agent with "full system control" and browser-history cleanup tasks; the opposite of read-only. Only its audit log was relevant. |
| PRANIDHI, cadlp | Prompt coaching and DLP proxy for enterprise chat use. We have no outbound LLM traffic to redact. |
| local-rag-llm | Ollama + LangChain + Chroma PDF chat. Our index is deliberately simpler and auditable. |
| ZKP-RA, SybilShield-Core, crisp-framework | DeFi zero-knowledge proofs, blockchain Sybil defence, biometric injection. Off-topic. |
| api-gateway-governance, imm-ci-framework, cyberfuse-ci, archforge | API gateway policy, identity maturity survey, CVE fusion, system-design site. Off-topic. |
| awesome-ai-security | A copy of another author's curated list (its README credits @ottosulin). Read the original if useful. |

**Order to do it in (each needs your OK):** (1) tool-description hashes in the manifest plus the
contextguard corpus as gate tests; (2) HMAC hand-offs between agents; (3) the windowed KL detector as
an RQ1 experiment against a slow-ramp attack; (4) walk mcp-security-checklist with `security-auditor`.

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

## Repos from the vishnuai pages, one by one (added on request)

All cloned at their latest commit on 4 Dec 2026 and read (licence, hook events, install method,
cloud keys). "Hooks" lists the Claude Code events the repo registers.

**/github-token-savers**

| Repo | Licence | Hooks / install | Verdict |
|---|---|---|---|
| rtk-ai/rtk | Apache-2.0 | PreToolUse + PostToolUse; `curl ... install.sh \| sh` | Avoid: rewrites every command's output before the agent sees it |
| mksglu/context-mode | **Elastic License 2.0** (not open source) | 6 events incl. PreToolUse, PostToolUse, UserPromptSubmit, PreCompact | Avoid: hooks everywhere, restrictive licence |
| tirth8205/code-review-graph | MIT | PostToolUse + SessionStart; local Tree-sitter graph, optional OpenAI/Voyage embeddings | Maybe later, local mode only, once `src/` is much bigger; not needed now |
| Mibayy/token-savior | MIT | 6 events, 69-tool MCP server | Avoid: 69 extra tools breaks our small pinned tool set |
| JuliusBrussee/caveman | Apache-2.0 | SessionStart + UserPromptSubmit; `curl ... install.sh` | Avoid: makes replies terse by injecting text into every prompt |
| drona23/claude-token-efficient | MIT | None; one CLAUDE.md | **Borrow 2 lines** (read before writing; don't guess APIs or versions). Already in our rules in spirit |
| ooples/token-optimizer-mcp | MIT | 6 events, very large repo (5,388 files); `curl ... install-hooks.sh` | Avoid |
| nadimtuhin/claude-token-optimizer | MIT | Setup prompts; installer fetches a second script from leanctx.com | Avoid: chained third-party installer |
| alexgreensh/token-optimizer | **PolyForm Noncommercial** | 6 events | Avoid: noncommercial licence and hooks on every event |
| zilliztech/claude-context | MIT | MCP server; needs Milvus/Zilliz and OpenAI or Voyage embeddings | Avoid: sends code to hosted embedding and vector services |

Why the group is "avoid": most put hooks on PreToolUse/PostToolUse and change what the agent sees
after our audit log records it; several install with piped scripts; their savings figures are their
own. The new hook rules block the piped-install pattern.

**/claude-code-repos**

| Repo | Licence | Verdict |
|---|---|---|
| obra/superpowers | MIT | Ideas only (section 3) |
| hesreallyhim/awesome-claude-code | CC licence, a list | Browse only |
| gsd-build/get-shit-done | MIT | Avoid: a full plan/execute workflow that overlaps `forgeguard-phase-build`; last commit May 2026 |
| thedotmack/claude-mem | Apache-2.0 | Avoid (section 13) |
| nextlevelbuilder/ui-ux-pro-max-skill | MIT | Maybe for the UI phase: a design skill with style data; registers a Stop hook, so vet it then |
| czlonkowski/n8n-mcp | MIT | Not relevant |
| kepano/obsidian-skills | MIT | Not relevant unless thesis notes live in Obsidian |
| HKUDS/LightRAG | MIT | Maybe later, same as cognee (section 8): heavier and less auditable than our BM25 index |
| affaan-m/everything-claude-code | MIT | Avoid: 4,951 files, hooks on 6 events, installers for unrelated tools |

**/github-skills-repos**: obra/superpowers (ideas only), coreyhaines31/marketingskills (not relevant),
PleasePrompto/notebooklm-skill (avoid, section 15), anthropics/skills (official; `pdf`, `xlsx`,
`skill-creator`, `mcp-builder` are the useful ones; install only what you need),
ComposioHQ/awesome-claude-skills (a list).

**/git-repos-vibe-coders**: shadcn-ui/ui and excalidraw/excalidraw (both MIT) are useful for the
dashboard and thesis diagrams. ollama is already our local-LLM plan. bruno, meilisearch, supabase,
nocodb, coolify, cline and public-apis are not needed.

**/3d-website-prompt**: a copy-paste React + GSAP + Tailwind prompt for a landing page framed as a
Nike clone, with a swoosh-like logo and images and videos from third-party hosts. Don't use it as is:
copying another brand's look and assets is a trademark and copyright problem. The GSAP techniques are
fine to learn from for a ForgeGuard project page.

**/claude-design**, **/stop-rate-limits**, **/claude-code-usage-tokens**, **/premium-website-resources**:
see the /resources notes below.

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
- **/resources** (checked in detail on request; 12 sub-pages opened). It is a hub of about 40 cards,
  mostly for content creation, video and marketing. Five sections are behind an email or "Get Access"
  gate and were not read. Nothing on it is specific to OT security or predictive maintenance. Sorted
  by use:

  **For ForgeGuard (the project)**
  - *Run Claude Code for free* (/run-claude-code-free): runs Ollama with `gpt-oss:20b` locally and
    points Claude Code at it (`ANTHROPIC_BASE_URL=http://localhost:11434`). The useful part for us is
    `gpt-oss:20b` on Ollama as a candidate **local LLM for plan task 2A.4** (LangGraph nodes), which
    keeps manuals and plant data on the machine. Check it fits the 8 GB light profile before choosing
    it; a 20B model usually needs more, so a smaller model may be needed there. Using it to replace
    Claude for coding work will be much weaker; that part is optional.
  - *Claude Code usage tokens* (/claude-code-usage-tokens): two settings worth trying,
    `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` and `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=80` (the page writes them
    with spaces around `=`, which fails in a shell). **Don't** follow its advice to route through
    OpenRouter: that sends code and prompts to a third party. The usage monitors it names were not reviewed.
  - *10 things to stop rate limits* (/stop-rate-limits): sensible habits (fresh chats, Projects for
    recurring files, turn off unused search). Its dates for peak-hour limits are its own claim; check
    Anthropic's docs.

  **For vibe coding (the dashboard and UI phase)**
  - *10 Git repos for vibe coders* (/git-repos-vibe-coders): shadcn-ui/ui and excalidraw are useful
    (UI parts; architecture diagrams for the thesis). ollama, bruno (API testing), meilisearch, supabase,
    nocodb, coolify, cline and public-apis are general tools we don't need now.
  - *Build & deploy* (/build-deploy) and *Claude Design* (/claude-design): v0, Vercel, 21st.dev,
    motionsites.ai. For public landing pages only. **Never** deploy the ForgeGuard dashboard this way:
    it must stay on 127.0.0.1 (rule 2 and the compose file). Claude Design needs a paid plan, and the
    motionsites links carry the page owner's tracking tags.
  - *7 premium website resources*: inspiration only (see above).

  **For research and writing**
  - *Beginner guide* (/beginner-guide): 9 learning links (deeplearning.ai, CS50 AI, Andrew Ng's ML
    course, Anthropic's prompt-engineering guide). Fine for background; nothing thesis-specific.
  - *KERNEL*, *Lyra*, *Thinking framework*, *300 Claude prompts*: prompt templates. The thinking
    framework's "challenge my plan" and "spot execution risks" prompts are handy for reviewing the
    thesis plan. KERNEL's statistics ("85% success vs 41%") have no source; never quote them.
  - *$300 Google Cloud credits* (/google-credits): needs a card or UPI hold; for image and video
    models. Not needed for ForgeGuard.

  **Not useful here**: face-swap app, AI films, Ramayan prompts, cold email with n8n, lead generation,
  "quick money", Instagram carousels, BTS videos, Kling, Clawdbot (a 24/7 Telegram agent), Meta data
  tips, AI job list, the paid filmmaking cohort.

## What did not load

- github.com/sudeshsudhii repository list: GitHub blocks automated reads of profile pages. Send the
  names of any repos you want checked. The sunilgentyala list is now covered by his profile README (6b).
- The Notion guide "30 Claude Plugins Sorted by the Job You Do" needs JavaScript. Paste its text or
  a PDF export to have it reviewed.
- vishnuai.in gated sections (XML prompting guide, learning materials, videos, templates, tools).

## Set up in the repo (4 Dec 2026, on Sandeep's request)

- New skill `.claude/skills/forgeguard-skill-vetting/SKILL.md`: scan, read, pin, record.
- `validate_bash.py` now blocks piped installers (`curl|sh`, `irm|iex`), `npx -y`, global
  `skills add -g`, hosted OCR (`--ocr hosted`) and OpenRouter; `tests/test_validate_bash_hook.py`
  checks each rule plus allowed commands as failure controls.
- `.claude/settings.json`: telemetry off (`DO_NOT_TRACK`, `DISABLE_TELEMETRY`, `TELEMETRY_DISABLED`)
  and `npx -y` denied.
- `forgeguard-phase-build`: failing test first, one change at a time, verify before claiming done
  (ideas from superpowers and agent-skills).
- `security-auditor`: walks the MCP Security Checklist and checks outside add-ons have a review row.
- `docs/SETUP.md` section 6: pinned optional tools and what not to install.
- `docs/PHASE_PLAN.md`: new tasks 1B.4b (slow-attack detector), 2A.4b (signed hand-offs),
  2A.7 (tool-description pinning), and contextguard corpus + pentest mutators in 2B.1.

Nothing was installed on Sandeep's PC. SkillSpector, anydoc and the official plugin are listed
with exact install steps for when he wants them.
