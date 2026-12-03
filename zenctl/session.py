"""Read Zen's sidebar state (spaces, tabs, folders) from zen-sessions.jsonlz4."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import lz4.block

from zenctl.profile import ZenError

MOZLZ4_MAGIC = b"mozLz40\0"


def read_mozlz4(path: Path) -> dict:
    data = path.read_bytes()
    if not data.startswith(MOZLZ4_MAGIC):
        raise ZenError(f"not a mozlz4 file: {path}")
    return json.loads(lz4.block.decompress(data[8:]))


def load_session(profile: Path) -> dict:
    main = profile / "zen-sessions.jsonlz4"
    candidates = [main]
    backups = profile / "zen-sessions-backup"
    if backups.is_dir():
        candidates += sorted(backups.glob("*.jsonlz4"), key=lambda p: p.stat().st_mtime, reverse=True)
    last_err: Exception | None = None
    for path in candidates:
        if not path.is_file():
            continue
        try:
            return read_mozlz4(path)
        except Exception as e:  # file may be mid-write; fall back to a backup
            last_err = e
    raise ZenError(f"cannot read Zen session in {profile}: {last_err or 'zen-sessions.jsonlz4 missing'}")


@dataclass
class Space:
    id: str
    name: str
    icon: str
    tab_count: int = 0


@dataclass
class Tab:
    title: str
    url: str
    space: str | None
    space_id: str | None
    folder: str | None
    pinned: bool
    essential: bool
    last_accessed: str | None
    sync_id: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Sidebar:
    spaces: list[Space]
    tabs: list[Tab]
    folders: dict[str, dict] = field(default_factory=dict)


def _tab_entry(raw: dict) -> tuple[str, str]:
    entries = raw.get("entries") or []
    idx = raw.get("index") or len(entries)
    if entries:
        e = entries[max(0, min(idx, len(entries)) - 1)]
        if e.get("url"):
            return e.get("title") or e["url"], e["url"]
    init = (raw.get("_zenPinnedInitialState") or {}).get("entry") or {}
    url = init.get("url") or ""
    return init.get("title") or url, url


def _iso(ms) -> str | None:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat(timespec="seconds")


def parse_sidebar(data: dict) -> Sidebar:
    spaces = [
        Space(id=s.get("uuid", ""), name=s.get("name", ""), icon=s.get("icon") or "")
        for s in data.get("spaces", [])
    ]
    by_id = {s.id: s for s in spaces}
    folders = {f["id"]: f for f in data.get("folders", []) if f.get("id")}

    def folder_path(fid: str | None) -> str | None:
        parts, seen = [], set()
        while fid and fid in folders and fid not in seen:
            seen.add(fid)
            parts.append(folders[fid].get("name") or "")
            fid = folders[fid].get("parentId")
        return "/".join(reversed(parts)) or None

    tabs: list[Tab] = []
    for raw in data.get("tabs", []):
        if raw.get("zenIsEmpty") or raw.get("zenIsGlance"):
            continue
        title, url = _tab_entry(raw)
        if not url:
            continue
        gid = raw.get("groupId")
        sid = raw.get("zenWorkspace") or (folders.get(gid) or {}).get("workspaceId")
        essential = bool(raw.get("zenEssential"))
        space = by_id.get(sid) if sid else None
        if space and not essential:
            space.tab_count += 1
        tabs.append(
            Tab(
                title=title,
                url=url,
                space=space.name if space else None,
                space_id=sid,
                folder=folder_path(gid),
                pinned=bool(raw.get("pinned")),
                essential=essential,
                last_accessed=_iso(raw.get("lastAccessed")),
                sync_id=raw.get("zenSyncId"),
            )
        )
    return Sidebar(spaces=spaces, tabs=tabs, folders=folders)


def find_space(sidebar: Sidebar, query: str) -> Space:
    q = query.strip().casefold()
    exact = [s for s in sidebar.spaces if s.name.casefold() == q or s.id.strip("{}").casefold() == q.strip("{}")]
    if len(exact) == 1:
        return exact[0]
    partial = [s for s in sidebar.spaces if q in s.name.casefold() or s.id.strip("{}").casefold().startswith(q.strip("{}"))]
    if len(partial) == 1:
        return partial[0]
    names = ", ".join(s.name for s in sidebar.spaces)
    if not partial:
        raise ZenError(f"space not found: {query} (spaces: {names})")
    raise ZenError(f"ambiguous space '{query}': {', '.join(s.name for s in partial)}")
