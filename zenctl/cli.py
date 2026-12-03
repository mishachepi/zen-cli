"""zenctl - CLI for Zen browser spaces and tabs."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

from zenctl import __version__
from zenctl.edit import add_tab, remove_tabs, validate_url
from zenctl.profile import ZenError, list_profiles, resolve_profile
from zenctl.session import Tab, find_space, load_session, parse_sidebar


def _dump(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _print_tabs(tabs: list[Tab], show_space: bool) -> None:
    current = object()
    for t in tabs:
        indent = ""
        if t.folder:
            indent = "  "
            if t.folder != current:
                print(f"📁 {t.folder}/")
        current = t.folder
        prefix = f"[{t.space or '⭐ essentials'}] " if show_space else ""
        print(f"{indent}{prefix}{t.title}\n{indent}  {t.url}  ({t.sync_id})")


def cmd_profiles(args) -> int:
    active = resolve_profile(args.profile)
    rows = [{"name": n, "path": str(p), "active": p == active} for n, p in list_profiles().items()]
    if args.json:
        _dump(rows)
    else:
        for r in rows:
            print(f"{'*' if r['active'] else ' '} {r['name']}  {r['path']}")
    return 0


def cmd_spaces(args) -> int:
    sb = parse_sidebar(load_session(resolve_profile(args.profile)))
    if args.json:
        _dump([s.__dict__ for s in sb.spaces])
    else:
        for s in sb.spaces:
            print(f"{s.icon or ' '} {s.name}  ({s.tab_count} tabs)  {s.id}")
    return 0


def cmd_tabs(args) -> int:
    sb = parse_sidebar(load_session(resolve_profile(args.profile)))
    tabs = sb.tabs
    if args.essentials:
        tabs = [t for t in tabs if t.essential]
    elif args.space:
        sid = find_space(sb, args.space).id
        tabs = [t for t in tabs if t.space_id == sid and not t.essential]
    if args.query:
        words = args.query.casefold().split()
        tabs = [t for t in tabs if all(w in f"{t.title} {t.url} {t.folder or ''}".casefold() for w in words)]
    if args.json:
        _dump([t.to_dict() for t in tabs])
    else:
        _print_tabs(tabs, show_space=not args.space)
    return 0


def cmd_open(args) -> int:
    validate_url(args.url)
    cmd = ["open", "-a", "Zen"] + (["-g"] if args.background else []) + [args.url]
    return subprocess.run(cmd, check=False).returncode


def cmd_add(args) -> int:
    tab = add_tab(resolve_profile(args.profile), args.space, args.url, args.title, args.folder)
    if args.json:
        _dump(tab.to_dict())
    else:
        where = f"{tab.space}/{tab.folder}" if tab.folder else tab.space
        print(f"added to {where}: {tab.title}  ({tab.sync_id})")
    return 0


def cmd_rm(args) -> int:
    removed = remove_tabs(resolve_profile(args.profile), sync_id=args.id, url=args.url,
                          space=args.space, allow_many=args.all)
    if args.json:
        _dump([t.to_dict() for t in removed])
    else:
        for t in removed:
            print(f"removed [{t.space or 'essentials'}] {t.title}  {t.url}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--profile", help="profile name or path (default: $ZEN_PROFILE or Zen's default)")
    common.add_argument("--json", action="store_true", help="JSON output")

    p = argparse.ArgumentParser(
        prog="zenctl",
        description="Zen browser spaces and tabs from the command line. "
        "Reads work while Zen runs (state is as of Zen's last session save); "
        "add/rm edit the session file and need Zen closed.",
    )
    p.add_argument("--version", action="version", version=f"zenctl {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("profiles", parents=[common], help="list Zen profiles").set_defaults(fn=cmd_profiles)
    sub.add_parser("spaces", parents=[common], help="list spaces (workspaces)").set_defaults(fn=cmd_spaces)

    t = sub.add_parser("tabs", parents=[common], help="list sidebar tabs")
    t.add_argument("space", nargs="?", help="space name or uuid (default: all)")
    t.add_argument("-e", "--essentials", action="store_true", help="only essentials")
    t.add_argument("-q", "--query", help="filter by words in title/url/folder")
    t.set_defaults(fn=cmd_tabs)

    o = sub.add_parser("open", parents=[common], help="open a URL in the running Zen")
    o.add_argument("url")
    o.add_argument("-g", "--background", action="store_true", help="don't bring Zen to front")
    o.set_defaults(fn=cmd_open)

    a = sub.add_parser("add", parents=[common], help="add a pinned tab to a space (Zen must be closed)")
    a.add_argument("space", help="space name or uuid")
    a.add_argument("url")
    a.add_argument("-t", "--title")
    a.add_argument("-f", "--folder", help="folder name or path inside the space")
    a.set_defaults(fn=cmd_add)

    r = sub.add_parser("rm", parents=[common], help="remove tabs (Zen must be closed)")
    r.add_argument("--id", help="tab sync id (shown by `zenctl tabs`)")
    r.add_argument("--url", help="exact URL")
    r.add_argument("--space", help="limit --url match to a space")
    r.add_argument("--all", action="store_true", help="remove every match")
    r.set_defaults(fn=cmd_rm)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except ZenError as e:
        print(f"zenctl: {e}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
