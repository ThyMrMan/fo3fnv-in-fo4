"""Relative paths from the games' own files, joined to a real folder.

A MODL, ICON, texture or archive path always uses backslashes, whatever system
the converter runs on, so `win_join` splits on them itself: `root / rel` would
keep the whole path as one file name off Windows. Also holds the namespace
folder converted assets sit under.
"""
import os
from pathlib import Path

from core.plugin_masters import master_dir, masters_from_export_header

__all__ = [
    "win_join",
    "DEFAULT_NAMESPACE",
    "namespace_for",
    "set_namespace",
    "current_namespace",
]

#: The namespace used until a plugin sets its own.
DEFAULT_NAMESPACE = 'tes4'

#: Carries the namespace into spawned workers and child processes.
NAMESPACE_ENV = 'TESCONV_ASSET_NAMESPACE'

_ACTIVE = {'ns': (os.environ.get(NAMESPACE_ENV) or DEFAULT_NAMESPACE).lower()}


def _chain_root(export_dir: Path) -> Path:
    """The masterless plugin at the root of this plugin's master chain.

    See: docs/reference/pipeline.md#master-resolution
    """
    seen = set()
    cur = export_dir
    while cur is not None and cur.name.lower() not in seen:
        seen.add(cur.name.lower())
        masters = masters_from_export_header(str(cur))
        if not masters:
            break
        dirs = [Path(master_dir(cur, m)) for m in masters]
        nxt = next((d for d in dirs
                    if d.is_dir() and d.name.lower() not in seen), None)
        if nxt is None:
            return dirs[0]
        cur = nxt
    return cur


def namespace_for(export_dir) -> str:
    """The asset namespace a plugin's converted files belong under.

    Named after the masterless plugin rooting the master chain, so one game's
    family shares a namespace and unrelated games cannot collide.
    See: docs/commentary/asset_convert_texture.md#per-game-asset-namespace
    """
    cur = _chain_root(Path(export_dir))
    stem = Path(cur.name).stem.lower() if cur is not None else ''
    if not stem or stem.startswith('oblivion'):
        return DEFAULT_NAMESPACE
    return ''.join(c for c in stem if c.isalnum()) or DEFAULT_NAMESPACE


def set_namespace(ns: str) -> None:
    """Make `ns` active here and in every process spawned from here on.

    See: docs/commentary/asset_convert_texture.md#namespace-crosses-process-boundaries
    """
    _ACTIVE['ns'] = (ns or DEFAULT_NAMESPACE).lower()
    os.environ[NAMESPACE_ENV] = _ACTIVE['ns']


def current_namespace() -> str:
    """The namespace in force for the plugin being converted."""
    return _ACTIVE['ns']


def win_join(root, rel: str) -> Path:
    """Join a backslash-form (game-format) relative path onto `root`.

    Accepts either separator in `rel` and treats both as path separators, which
    is what the game's own loaders do.  Empty segments (a leading separator, or
    a doubled one) are dropped, so `rel` can never escape `root` the way
    `Path(root) / '\\abs.nif'` would.
    """
    parts = [p for p in str(rel).replace('/', '\\').split('\\') if p]
    return Path(root).joinpath(*parts)
