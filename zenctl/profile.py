"""Locate the Zen profile directory."""

from __future__ import annotations

import configparser
import os
from pathlib import Path


class ZenError(Exception):
    pass


def zen_home() -> Path:
    env = os.environ.get("ZEN_HOME")
    if env:
        return Path(env).expanduser()
    return Path.home() / "Library" / "Application Support" / "zen"


def _read_ini(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    if path.is_file():
        cp.read(path, encoding="utf-8")
    return cp


def _profiles(home: Path) -> dict[str, Path]:
    cp = _read_ini(home / "profiles.ini")
    out: dict[str, Path] = {}
    for section in cp.sections():
        if not section.startswith("Profile"):
            continue
        s = cp[section]
        rel = s.get("IsRelative", "1") == "1"
        p = Path(s.get("Path", ""))
        out[s.get("Name", section)] = home / p if rel else p
    return out


def list_profiles() -> dict[str, Path]:
    return _profiles(zen_home())


def resolve_profile(spec: str | None = None) -> Path:
    """Resolve a profile from a path, a profile name, or Zen's install default.

    Priority: explicit spec > $ZEN_PROFILE > installs.ini default > profiles.ini Default=1.
    """
    home = zen_home()
    spec = spec or os.environ.get("ZEN_PROFILE")
    if spec:
        p = Path(spec).expanduser()
        if p.is_dir():
            return p
        profiles = _profiles(home)
        if spec in profiles:
            return profiles[spec]
        for name, path in profiles.items():
            if path.name == spec or name.casefold() == spec.casefold():
                return path
        raise ZenError(f"profile not found: {spec} (known: {', '.join(profiles) or 'none'})")

    installs = _read_ini(home / "installs.ini")
    for section in installs.sections():
        default = installs[section].get("Default")
        if default and (home / default).is_dir():
            return home / default

    cp = _read_ini(home / "profiles.ini")
    for section in cp.sections():
        s = cp[section]
        if section.startswith("Profile") and s.get("Default") == "1":
            p = Path(s.get("Path", ""))
            p = home / p if s.get("IsRelative", "1") == "1" else p
            if p.is_dir():
                return p

    raise ZenError(f"no Zen profile found under {home}")
