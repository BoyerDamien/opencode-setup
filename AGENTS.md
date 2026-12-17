# AGENTS.md

## What this repo is
Centralized, version-controlled OpenCode config: agents, subagents, skills, commands, rules, plugins, MCP servers, and permission rules.

## Setup
- **No secrets.** Never commit tokens, API keys, or credentials. Use env vars or references instead.
- Keep changes minimal — this repo is shared config, not application code.
- Target location for OpenCode to consume: files under `.opencode/` and root-level `opencode.json` / `opencode.jsonc`.
- After cloning, run `mise install` once. It runs two idempotent scripts:
  - `bin/setup-zshrc.sh` appends `OPENCODE_ENABLE_EXA=1` to `~/.zshrc` and `~/.zshenv` (marker-based, safe to re-run, zsh only).
  - `bin/setup-opencode.sh` symlinks the repo's config into `~/.config/opencode/` so OpenCode can discover it from any directory.
  Then `source ~/.zshrc` or open a new shell.

## Before editing
- If editing OpenCode itself (opencode.json, .opencode/**, ~/.config/opencode/**), use the `customize-opencode` skill.
- Prefer referencing shared instructions via `opencode.json` `instructions` rather than duplicating prose here.

## When adding config
- Agents/subagents/skills/plugins/MCP servers/permission rules live under `.opencode/`.
- Verify any new agent or skill loads: run `opencode` and confirm it appears.
- Do not introduce build, lint, or CI workflows unless the repo needs them. Existing checks:
  `node --test` (from the repo), `bin/verify-install.sh` (after installation), and `OPENCODE_INTEGRATION=1 node --test`
  (runtime smoke test; needs the OpenCode 2.4.1 service already running; report passed, failed and skipped separately).
- `gitleaks` (pinned in `mise.toml`) is a local pre-commit check, not a build, lint or CI workflow.

## Reducing agent hallucinations

This repo uses empirically-validated patterns to reduce LLM hallucinations
in code generation tasks. Full details and sources in
`.opencode/instructions/anti-hallucination.md`. The core rules:

- Prefer **retrieval-led reasoning over pre-training-led reasoning** —
  consult files in the repo before relying on training data.
- Use **decision tables** for ambiguity (multiple reasonable approaches).
- Use **real-code examples** of 3-10 lines, copied from this repo.
- Pair every **"Don't"** with a **"Do"**.
- For multi-step tasks, write **numbered procedural workflows**.
- **Test before claiming done** (`bash -n` on shell scripts, `gitleaks git --staged --redact`
  before commit).
- **Quote sources** when citing patterns or numbers; do not paraphrase
  from memory.

Explicitly avoided (measured to hurt performance in arxiv 2602.11988 and
Augment's internal study):

- Repository arch overview sections
- Files longer than 150 lines
- LLM-generated context files
- Bare "don'ts" without paired "dos"
- One-line "do not hallucinate" directives

## Model tiers

Superpowers runs a controller that delegates implementation to tiered
subagents. The `controller` is the primary agent; the rest are subagents it
dispatches via the `task` tool.

| Agent        | Model                                                     | Role                                                       |
| ------------ | --------------------------------------------------------- | ---------------------------------------------------------- |
| `controller` | `amazon-bedrock/global.openai.gpt-6.2-sol`                 | Primary — coordinates, reads plan, dispatches, never codes  |
| `main`       | `amazon-bedrock/global.openai.gpt-6.2-sol`                   | Standard implementer: integration, multi-file, debugging    |
| `fast`       | `amazon-bedrock/global.openai.gpt-6-luna` (variant: max)     | Mechanical implementer: 1-2 files, complete spec             |
| `builder`    | `amazon-bedrock/global.openai.gpt-6.2-astra`        | Hard implementer: design judgment, fix-loop rounds 4-5       |
| `architect`  | `amazon-bedrock/global.openai.gpt-6.2-astra`        | Structural review gate between spec and plan (read-only)     |
| `advisor`    | `amazon-bedrock/global.openai.gpt-6.2-astra`        | Read-only review, advice, architecture (never edits)         |
| `search-agent` | `amazon-bedrock/global.openai.gpt-6.2-sol`                 | External/current research and read-only internal sources    |

Decision table (Superpowers "Model Selection"):

| Task difficulty                                   | Dispatch  |
| ------------------------------------------------- | --------- |
| Mechanical only: 1-2 files, complete spec         | `fast`    |
| Integration/judgment: multi-file, debugging       | `main`    |
| Hard: design judgment, broad codebase, escalation | `builder` |
| Review (task or final whole-branch)               | `advisor` |

The `advisor` is read-only: it can read files and run read-only commands, but
never modifies anything. The `controller` never writes code itself — it
delegates everything and keeps its context clean for coordination.
