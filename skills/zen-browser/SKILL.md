---
name: zen-browser
description: This skill should be used when the user asks about or wants to change their Zen browser spaces and tabs — "what's in my Zen", "find the tab about X in Zen", "open this in Zen", "add a tab to the <space> space", "remove this tab from Zen", "что у меня в Zen", "найди вкладку в Zen", "добавь вкладку в спейс", "удали вкладку из Zen". Uses the zenctl CLI (macOS only).
allowed-tools: Bash(zenctl:*), Bash(uvx:*), Bash(pgrep:*), AskUserQuestion
---

# Zen Browser

Zen spaces and tabs through the [`zenctl`](https://github.com/mishachepi/zen-cli) CLI.

## Run

`zenctl` if installed, else (write it out in full each time, not via a shell variable):

```bash
uvx --from git+https://github.com/mishachepi/zen-cli zenctl <args>
```

| Need | Command |
|------|---------|
| Spaces | `zenctl spaces --json` |
| Tabs in a space | `zenctl tabs "<space>" --json` |
| Essentials | `zenctl tabs -e --json` |
| Find a tab | `zenctl tabs -q "<words>" --json` |
| Open a URL now | `zenctl open <url>` |
| Add a tab | `zenctl add "<space>" <url> [-t "<title>"] [-f "<folder>"]` |
| Remove a tab | `zenctl rm --id <sync_id>` (id from `tabs --json`) |

## Rules

- **Reads** work while Zen runs, as of its last save — a tab opened seconds ago may be missing.
  Prefer one space or `-q` over listing everything.
- **`add` / `rm` need Zen closed.** Don't quit Zen yourself — ask the user to (Cmd+Q) and wait.
- **Confirm before `rm`:** show title, URL and space, get a yes.
- Every write is backed up to `~/.zenctl/backups/`.
- An error (`zenctl: …`, exit 2) says what's wrong — e.g. an ambiguous space lists the options; ask which one.
- Not supported: switching the active space, creating or deleting spaces.
