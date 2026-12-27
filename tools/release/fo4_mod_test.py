"""Manifest-driven FO3/FNV mod testing workflow: Tier 1 static audit, script-only mod hotfixes,
and mirrored single-MO2 profile sync (`FNV_VNV` / `FO3_Mods`).

    py -3.14 -m tools.release.fo4_mod_test status [--game fnv|fo3|all] [--mo2 DIR]
    py -3.14 -m tools.release.fo4_mod_test audit [--game fnv|fo3|all] [--mod NAME ...] [--strict] [--json]
    py -3.14 -m tools.release.fo4_mod_test hotfix [--game fnv|fo3] [--mod NAME ...] [--dry-run]
    py -3.14 -m tools.release.fo4_mod_test sync-profile [--game fnv|fo3] [--mo2 DIR] [--dry-run]

See: docs/reference/python_tools.md
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from fo4_import.app import settings as app_settings
from fo4_import.base.source_ids import is_master
from fo4_import.pipeline.code_tag import ROOT
from fo4_import.pipeline.script_hotfix import MOD_SUFFIX, hotfix_mod
from tools.validate.fo4_mod_audit import audit_plugin, format_report

#: Per-game mod test manifests.
MANIFESTS = {'fnv': ROOT / 'tests' / 'mods' / 'fnv_mods.json', 'fo3': ROOT / 'tests' / 'mods' / 'fo3_mods.json'}
#: MO2 profile files copied when bootstrapping a new mirrored mod profile from its base profile.
BASE_PROFILE_FILES = ('archives.txt', 'fallout4.ini', 'fallout4custom.ini', 'fallout4prefs.ini', 'initweaks.ini',
                      'loadorder.txt', 'lockedorder.txt', 'modlist.txt', 'plugins.txt', 'settings.ini')
#: The end of the names of the mods that must remain at the top of modlist.txt (highest MO2 priority).
TOP_MODS = ('F3NV - LOD', MOD_SUFFIX)
#: Tail plugins that must sit after converted mods in plugins.txt / loadorder.txt.
TAIL_PLUGINS = ('F3NV - LOD.esp',)


# ---------------------------------------------------------------------------
#  Manifest & MO2 resolution
# ---------------------------------------------------------------------------


def default_mo2() -> Path:
    """Resolve the active MO2 root from `F3NV_MO2`, `fo4_laptop.json`, or `C:/Modlists/fo3fnv-in-fo4`."""
    env = os.environ.get('F3NV_MO2')
    if env:
        return Path(env)
    cfg_path = app_settings.config_dir() / 'fo4_laptop.json'
    if cfg_path.is_file():
        data = json.loads(cfg_path.read_text(encoding='utf-8'))
        if data.get('mo2'):
            return Path(data['mo2'])
    return Path(r'C:\Modlists\fo3fnv-in-fo4')


def load_manifests(game: str) -> list:
    """Loaded manifest dicts for `game` (`fnv`, `fo3`, or `all`)."""
    keys = ('fnv', 'fo3') if game == 'all' else (game,)
    return [json.loads(MANIFESTS[k].read_text(encoding='utf-8')) for k in keys]


def select_mods(manifest: dict, names: list) -> list:
    """Entries of `manifest['mods']` matching any of `names` (by name, plugin or mod_dir), or all when empty."""
    if not names:
        return list(manifest['mods'])
    wanted = {n.lower() for n in names}
    return [m for m in manifest['mods']
            if {m['name'].lower(), m['plugin'].lower(), m['mod_dir'].lower()} & wanted]


def plugin_path(mo2: Path, entry: dict) -> Path:
    """Built plugin path under `<mo2>/mods/<mod_dir>/<plugin>`."""
    return mo2 / 'mods' / entry['mod_dir'] / entry['plugin']


# ---------------------------------------------------------------------------
#  Commands: status, audit, hotfix
# ---------------------------------------------------------------------------


def cmd_status(args) -> int:
    """Print one status line per manifest mod (built state, profile flag, story test)."""
    for manifest in load_manifests(args.game):
        prof_dir = args.mo2 / 'profiles' / manifest['profile']
        print(f"=== {manifest['game'].upper()} (profile={manifest['profile']}, exists={prof_dir.is_dir()}) ===")
        if not manifest['mods']:
            print('  (no mods listed yet)')
        for entry in select_mods(manifest, args.mod):
            path = plugin_path(args.mo2, entry)
            state = 'built' if path.is_file() else 'not built'
            flag = 'enabled' if entry.get('profile_enabled') else 'optional'
            story = entry.get('story', '-')
            print(f"  {entry['name']:18s} {entry['plugin']:32s} [{state:9s} | {flag:8s}]  {story}")
    return 0


def cmd_audit(args) -> int:
    """Run Tier 1 static `fo4_mod_audit` across all built manifest mods."""
    reports = []
    for manifest in load_manifests(args.game):
        mods = args.mo2 / 'mods'
        for entry in select_mods(manifest, args.mod):
            path = plugin_path(args.mo2, entry)
            if not path.is_file():
                continue
            hotfixes = [mods / manifest['hotfix_mod'], hotfix_mod(mods, path)]
            reports.append(audit_plugin(path, [mod for mod in hotfixes if mod.is_dir()], strict=args.strict))
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        print('\n'.join(format_report(r) for r in reports) if reports else 'No built mods found to audit.')
    return 0 if all(r['ok'] for r in reports) else 1


def cmd_hotfix(args) -> int:
    """Run `tools.release.fo4_hotfix` on each built manifest mod plugin."""
    rc = 0
    for manifest in load_manifests(args.game):
        for entry in select_mods(manifest, args.mod):
            path = plugin_path(args.mo2, entry)
            if not path.is_file():
                print(f"SKIP {entry['name']}: {path} not built")
                continue
            cmd = [sys.executable, '-m', 'tools.release.fo4_hotfix', '--plugin', str(path), '--mods',
                   str(args.mo2 / 'mods')]
            if args.dry_run:
                cmd.append('--dry-run')
            print(f"--- hotfix {entry['plugin']} ---", flush=True)
            proc = subprocess.run(cmd, cwd=ROOT, check=False)
            if proc.returncode != 0:
                rc = proc.returncode
    return rc


# ---------------------------------------------------------------------------
#  Command: sync-profile
# ---------------------------------------------------------------------------


def _ensure_profile(mo2: Path, profile: str, base_profile: str, dry_run: bool) -> Path:
    """Ensure `<mo2>/profiles/<profile>` exists, cloning config files from `base_profile` if needed."""
    target = mo2 / 'profiles' / profile
    if target.is_dir() or dry_run:
        return target
    source = mo2 / 'profiles' / base_profile
    if not source.is_dir():
        raise SystemExit(f'base profile {source} does not exist')
    target.mkdir(parents=True, exist_ok=True)
    for name in BASE_PROFILE_FILES:
        src = source / name
        if src.is_file():
            shutil.copy2(src, target / name)
    return target


def _insert_modlist(lines: list, mod_names: list) -> list:
    """Return updated MO2 `modlist.txt` lines with `mod_names` enabled right below TOP_MODS."""
    existing = {line[1:].strip().lower(): i for i, line in enumerate(lines) if line and line[0] in '+-'}
    out = list(lines)
    to_add = []
    for name in mod_names:
        idx = existing.get(name.lower())
        if idx is not None:
            out[idx] = '+' + name
        else:
            to_add.append('+' + name)
    if not to_add:
        return out
    insert_at = 0
    for i, line in enumerate(out):
        if line.startswith('#') or (line and line[0] in '+-' and line[1:].strip().endswith(TOP_MODS)):
            insert_at = i + 1
        elif insert_at:
            break
    return out[:insert_at] + to_add + out[insert_at:]


def _insert_plugins(lines: list, plugins: dict, starred: bool) -> list:
    """`plugins.txt` (`starred=True`) or `loadorder.txt` `lines` with `plugins` ({name: is a master}) in their
    order: the masters after every other .esm, the rest before TAIL_PLUGINS.
    See: docs/fork/fo4_plugin_layout.md#master-mark
    """
    prefix, ours = '*' if starred else '', {name.lower() for name in plugins}
    names = [line.lstrip('*').strip() for line in lines]
    kept = [(line, name) for line, name in zip(lines, names) if name.lower() not in ours]
    esm_at = max((i + 1 for i, (_, name) in enumerate(kept) if name.lower().endswith('.esm')), default=0)
    tail_at = next((i for i, (_, name) in enumerate(kept) if name in TAIL_PLUGINS), len(kept))
    out, tail_at = [line for line, _ in kept], max(esm_at, tail_at)
    masters, others = ([prefix + p for p, master in plugins.items() if master is kind] for kind in (True, False))
    return out[:esm_at] + masters + out[esm_at:tail_at] + others + out[tail_at:]


def cmd_sync_profile(args) -> int:
    """Ensure the mirrored MO2 profile exists and enables all `profile_enabled` built mods from the manifest."""
    for manifest in load_manifests(args.game):
        prof = _ensure_profile(args.mo2, manifest['profile'], manifest['base_profile'], args.dry_run)
        enabled = [e for e in manifest['mods'] if e.get('profile_enabled') and plugin_path(args.mo2, e).is_file()]
        mod_dirs = [e['mod_dir'] for e in enabled]
        plugins = {e['plugin']: is_master(plugin_path(args.mo2, e)) for e in enabled}
        if args.dry_run:
            print(f"[dry-run] profile={prof} mods={mod_dirs} plugins={list(plugins)}")
            continue
        for fname, updater in (('modlist.txt', lambda ls: _insert_modlist(ls, mod_dirs)),
                               ('plugins.txt', lambda ls: _insert_plugins(ls, plugins, starred=True)),
                               ('loadorder.txt', lambda ls: _insert_plugins(ls, plugins, starred=False))):
            fpath = prof / fname
            old = fpath.read_text(encoding='utf-8').splitlines() if fpath.is_file() else []
            new = updater(old)
            if new != old:
                shutil.copy2(fpath, fpath.with_suffix(fpath.suffix + '.bak'))
                fpath.write_text('\n'.join(new) + '\n', encoding='utf-8')
                print(f'updated {fpath}')
        print(f"profile {manifest['profile']} synced ({len(enabled)} enabled built mods)")
    return 0


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------


def main(argv=None) -> int:
    """Parse arguments and dispatch to status, audit, hotfix or sync-profile."""
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('status', 'audit', 'hotfix', 'sync-profile'):
        sp = sub.add_parser(name)
        sp.add_argument('--game', choices=('fnv', 'fo3', 'all'), default='all' if name in ('status', 'audit') else 'fnv')
        sp.add_argument('--mo2', type=Path, default=default_mo2(), help='MO2 instance folder')
        if name in ('status', 'audit', 'hotfix'):
            sp.add_argument('--mod', action='append', default=[], help='Limit to named mod(s)')
        if name == 'audit':
            sp.add_argument('--strict', action='store_true', help='Fail on unfilled ScriptRunner/TES4Host properties')
            sp.add_argument('--json', action='store_true', help='Print JSON output')
        if name in ('hotfix', 'sync-profile'):
            sp.add_argument('--dry-run', action='store_true', help='Show planned changes without writing')
    args = ap.parse_args(argv)
    dispatch = {'status': cmd_status, 'audit': cmd_audit, 'hotfix': cmd_hotfix, 'sync-profile': cmd_sync_profile}
    return dispatch[args.cmd](args)


if __name__ == '__main__':
    sys.exit(main())
