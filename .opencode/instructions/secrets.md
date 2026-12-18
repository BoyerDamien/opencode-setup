# Secrets policy

## Rule
Never commit secrets, API keys, tokens, credentials, or any sensitive data to this repo. This applies to all files: `opencode.json`, `tui.json`, `mcp`, `provider`, `agent`, `command`, `skill`, `prompt`, and any file under `.opencode/`.

## How to reference secrets
- **Environment variable**: `"apiKey": "{env:ANTHROPIC_API_KEY}"` — the user sets it in their shell.
- **External file**: `"apiKey": "{file:~/.secrets/openai-key}"` — keep secrets outside the repo entirely.
- **Per-user override**: after `bin/setup-opencode.sh`, `~/.config/opencode/opencode.json` is a symlink to this repo's `opencode.json`; put only `{env:…}` or `{file:…}` references there, never a value. Use per-project overrides for user-specific settings — keep this repo generic.

## Before committing
- `gitleaks git --staged --redact` must exit 0 (run from the repo root).
- If `gitleaks` is not found, run `(cd ~ && mise install gitleaks@8.30.1)` from outside this clone (inside it, mise runs the setup hooks that edit shell and global config), then rerun the scan from the repo root; never skip the scan or substitute `git grep`.
- Never paste real keys in examples, tests, or commit messages.
