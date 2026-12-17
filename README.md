# zen-cli

`zenctl` — command-line access to [Zen browser](https://zen-browser.app) spaces and tabs.
Python, macOS. The Zen sibling of [arc-mcp](https://github.com/mishachepi/arc-mcp), CLI-first.

Zen is Firefox-based and has no AppleScript, so `zenctl` works on the profile's
`zen-sessions.jsonlz4` — the file where Zen keeps spaces, pinned tabs, essentials and folders.

## Install

```bash
uv tool install git+https://github.com/mishachepi/zen-cli
# or run without installing:
uvx --from git+https://github.com/mishachepi/zen-cli zenctl spaces
```

## Agent skill

`skills/zen-browser` teaches Claude Code, Codex and pi to use `zenctl`:

```bash
npx skills add mishachepi/zen-cli -g
```

## Commands

| Command | What it does | Zen state |
|---|---|---|
| `zenctl spaces` | list spaces: icon, name, tab count, uuid | any |
| `zenctl tabs [SPACE] [-e] [-q WORDS]` | list sidebar tabs (folders shown as `📁 path/`), `-e` essentials only, `-q` filter | any |
| `zenctl open URL [-g]` | open a URL in Zen (`-g` keeps it in the background) | running |
| `zenctl add SPACE URL [-t TITLE] [-f FOLDER]` | add a pinned tab to the end of a space or folder | **closed** |
| `zenctl rm --id SYNC_ID` / `--url URL [--space S] [--all]` | remove tabs | **closed** |
| `zenctl profiles` | list profiles, `*` marks the one in use | any |

Every command takes `--json` and `--profile NAME|PATH`. `SPACE` matches a name (exact, then
substring, case-insensitive) or a uuid. Tab ids (`zenSyncId`) are printed by `zenctl tabs`.

Profile resolution: `--profile` > `$ZEN_PROFILE` > Zen's install default (`installs.ini`) >
`profiles.ini` `Default=1`. `$ZEN_HOME` overrides `~/Library/Application Support/zen`.

## Notes

- **Reads while Zen runs** show the state as of Zen's last session save (it writes the file
  periodically and on quit), so a tab opened seconds ago may not be listed yet.
- **Writes need Zen closed.** Zen holds the session in memory and would overwrite the edit on quit;
  `add` / `rm` refuse to run while Zen is up.
- Before each write the session file is copied to `~/.zenctl/backups/` (last 20 kept) and the new
  file replaces the old one atomically. To roll back: quit Zen and copy a backup over
  `<profile>/zen-sessions.jsonlz4`.
- `open` accepts only `http(s)` URLs; Zen opens it in the current space.

## License

MIT
