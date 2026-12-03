"""Add/remove sidebar tabs by editing zen-sessions.jsonlz4.

Zen keeps the session in memory and rewrites the file on its own schedule, so every
write requires Zen to be closed. Before each write the current file is copied to
~/.zenctl/backups (rotated), and the new file replaces the old one atomically.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import lz4.block

from zenctl.profile import ZenError
from zenctl.session import MOZLZ4_MAGIC, Sidebar, Tab, find_space, parse_sidebar, read_mozlz4

SESSION_FILE = "zen-sessions.jsonlz4"
BACKUP_DIR = Path.home() / ".zenctl" / "backups"
MAX_BACKUPS = 20
SYSTEM_PRINCIPAL = '{"3":{}}'


def is_zen_running(profile: Path) -> bool:
    """True if a Zen instance uses this profile.

    Zen's content/GPU helpers carry `-profile <path>` on their command line; the main
    process does not. If Zen runs but no helper names any profile, assume it is ours.
    """
    r = subprocess.run(["ps", "-axww", "-o", "command="], capture_output=True, text=True, check=False)
    procs = [line for line in r.stdout.splitlines() if "Zen.app/Contents/MacOS/" in line]
    if not procs:
        return False
    if any(str(profile) in line for line in procs):
        return True
    return not any(" -profile " in line for line in procs)


def ensure_zen_closed(profile: Path) -> None:
    if is_zen_running(profile):
        raise ZenError(
            "Zen is running with this profile. It holds the session in memory and would "
            "overwrite the edit. Quit Zen (Cmd+Q) and retry."
        )


def validate_url(url: str) -> str:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ZenError(f"only http(s) URLs are allowed: {url}")
    return url


def write_mozlz4(path: Path, data: dict) -> None:
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    payload = MOZLZ4_MAGIC + lz4.block.compress(raw, store_size=True)
    fd, tmp_name = tempfile.mkstemp(prefix="zen-sessions.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def create_backup(profile: Path) -> Path:
    src = profile / SESSION_FILE
    BACKUP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dst = BACKUP_DIR / f"{profile.name.replace(' ', '_')}.{stamp}.jsonlz4"
    shutil.copy2(src, dst)
    os.chmod(dst, 0o600)
    backups = sorted(BACKUP_DIR.glob("*.jsonlz4"), key=lambda p: p.stat().st_mtime)
    for old in backups[:-MAX_BACKUPS]:
        old.unlink(missing_ok=True)
    return dst


def _load(profile: Path) -> tuple[Path, dict]:
    path = profile / SESSION_FILE
    if not path.is_file():
        raise ZenError(f"{SESSION_FILE} not found in {profile}")
    return path, read_mozlz4(path)


def _find_folder(data: dict, space_id: str, name: str) -> dict:
    """Find a folder in a space by name or slash path (e.g. 'work/docs')."""
    folders = [f for f in data.get("folders", []) if f.get("workspaceId") == space_id]
    by_id = {f["id"]: f for f in folders}

    def path(f: dict) -> str:
        parts, seen = [], set()
        while f and f["id"] not in seen:
            seen.add(f["id"])
            parts.append(f.get("name") or "")
            f = by_id.get(f.get("parentId"))
        return "/".join(reversed(parts))

    q = name.strip("/").casefold()
    hits = [f for f in folders if path(f).casefold() == q] or [f for f in folders if (f.get("name") or "").casefold() == q]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ZenError(f"folder not found in space: {name}")
    raise ZenError(f"ambiguous folder '{name}': {', '.join(path(f) for f in hits)}")


def add_tab(profile: Path, space: str, url: str, title: str | None = None, folder: str | None = None) -> Tab:
    ensure_zen_closed(profile)
    validate_url(url)
    path, data = _load(profile)
    target = find_space(parse_sidebar(data), space)
    group = _find_folder(data, target.id, folder) if folder else None

    tabs = data.setdefault("tabs", [])
    folder_ids = {f.get("id"): f.get("workspaceId") for f in data.get("folders", [])}

    def in_space(t: dict) -> bool:
        return (t.get("zenWorkspace") or folder_ids.get(t.get("groupId"))) == target.id and not t.get("zenEssential")

    template = next((t for t in tabs if in_space(t) and not t.get("zenIsEmpty")), None)
    if template is None:
        template = next((t for t in tabs if not t.get("zenEssential") and not t.get("zenIsEmpty")), {})
    now = int(time.time() * 1000)
    title = title or url
    tab = copy.deepcopy(template)
    for k in ("groupId", "image", "_zenIsActiveTab", "zenLiveFolderItemId", "userTypedValue", "userTypedClear", "searchMode", "extData"):
        tab.pop(k, None)
    tab.update(
        {
            "entries": [{"url": url, "title": title, "triggeringPrincipal_base64": SYSTEM_PRINCIPAL}],
            "index": 1,
            "lastAccessed": now,
            "pinned": True,
            "hidden": False,
            "zenWorkspace": target.id,
            "zenSyncId": f"{now}-{uuid.uuid4()}",
            "zenEssential": False,
            "zenPinnedIcon": None,
            "zenIsEmpty": False,
            "zenHasStaticIcon": False,
            "zenGlanceId": None,
            "zenIsGlance": False,
            "_zenPinnedInitialState": {"entry": {"url": url, "title": title}, "image": None},
            "attributes": {},
            "userContextId": tab.get("userContextId", 0),
        }
    )
    if group:
        tab["groupId"] = group["id"]

    # Insert after the last tab of the same folder (or space), so it lands at the end of it.
    anchor = -1
    for i, t in enumerate(tabs):
        if group:
            if t.get("groupId") == group["id"]:
                anchor = i
        elif in_space(t):
            anchor = i
    tabs.insert(anchor + 1 if anchor >= 0 else len(tabs), tab)

    create_backup(profile)
    write_mozlz4(path, data)
    return next(t for t in parse_sidebar(data).tabs if t.sync_id == tab["zenSyncId"])


def remove_tabs(profile: Path, *, sync_id: str | None = None, url: str | None = None,
                space: str | None = None, allow_many: bool = False) -> list[Tab]:
    """Remove tabs by sync id, or by URL (exact, optionally within a space)."""
    if not sync_id and not url:
        raise ZenError("give --id or --url")
    ensure_zen_closed(profile)
    path, data = _load(profile)
    sidebar: Sidebar = parse_sidebar(data)
    space_id = find_space(sidebar, space).id if space else None

    matches = [
        t for t in sidebar.tabs
        if (sync_id and t.sync_id == sync_id)
        or (url and t.url == url and (space_id is None or t.space_id == space_id))
    ]
    if not matches:
        raise ZenError("no matching tab")
    if len(matches) > 1 and not allow_many:
        lines = "\n".join(f"  {t.sync_id}  [{t.space}] {t.title}" for t in matches)
        raise ZenError(f"{len(matches)} tabs match; pass --all or pick one with --id:\n{lines}")

    ids = {t.sync_id for t in matches}
    data["tabs"] = [t for t in data.get("tabs", []) if t.get("zenSyncId") not in ids]
    create_backup(profile)
    write_mozlz4(path, data)
    return matches
