"""Tier 1 post-build static audit for converted FO3/FNV mods: catches missing .pex scripts, unfilled
ScriptRunner/TES4Host VMAD properties, missing Config/*.ini files, and failed stamps in seconds without
launching Fallout 4.

    py -3.14 -m tools.validate.fo4_mod_audit <plugin.esp ...> [--hotfix DIR] [--plugin-dirs DIR ...] [--json]

See: docs/reference/python_tools.md
"""

import argparse
import collections
import json
import re
import sys
from pathlib import Path

from fo4_import.base.ba2 import Archive
from fo4_import.base.install import file_masters
from fo4_import.pipeline.build_plan import stamp_options
from fo4_import.pipeline.build_steps import stamp_path
from fo4_import.spike.script import stage_dir
from record_convert.base.plugin_reader import subrecords, walk
from tools.release.fo4_hotfix import PROPERTY as PROP_RE
from tools.validate.fo4_audit import OPTIONAL_PROPERTIES, OPTIONAL_SCRIPT_PROPERTIES, VALUE_TYPES, vmad_scripts

#: Quest EditorID prefixes whose attached scripts bootstrap mod runtime (ScriptRunner / UDF event hosts).
HOST_QUEST_PREFIXES = ('f3nvscriptrunner_', 'tes4host_', 'fnv_f3nvscriptrunner_', 'fnv_tes4host_')
#: Property prefixes left unfilled by design on generated ScriptRunner/UDF host quests.
UDF_SKIP_PREFIXES = ('tes4qvar_', '_editoridtoformid__')
#: Matches F3NV_Extender.GetINI*("Section:Key", "Mod.ini", ...) calls in converted Papyrus.
INI_CALL = re.compile(r'\bGetINI(?:Float|Int|String|Section)\w*\(\s*"[^"]*"\s*,\s*"([^"]+\.ini)"'
                      r'(?:\s*,\s*"([^"]*)")?', re.I)
#: Matches ;NE: or ;TODO: markers left in converted Papyrus.
NE_MARKER = re.compile(r';\s*(?:NE|TODO):\s*(.+)')
#: Matches the leading command word inside a ;NE: / ;TODO: marker.
NE_CMD = re.compile(r'(?:TODO:\s*)?(?:[\w.]+\.)?([A-Za-z_]\w*)')
#: Shared engine/helper scripts always shipped by FO4, F4SE, Cleanroom UI or the base game.
BUILTIN_PREFIXES = ('f3nv_', 'tes4polyfill', 'crui_', 'mcm', 'default', 'actor', 'quest', 'objectreference')


# ---------------------------------------------------------------------------
#  Archive & plugin script inventory
# ---------------------------------------------------------------------------


def ba2_scripts(data_dir: Path, plugin_stem: str) -> set:
    """Lowercase `.pex` stems packed in `<data_dir>/<plugin_stem> - Main.ba2`, empty when absent."""
    archive = data_dir / f'{plugin_stem} - Main.ba2'
    if not archive.is_file():
        return set()
    return {Path(name).stem.lower() for name in Archive(archive, folders=('scripts',)).entries if name.endswith('.pex')}


def loose_scripts(folder: Path) -> set:
    """Lowercase `.pex` stems under `<folder>/Scripts`, empty when absent."""
    scripts = folder / 'Scripts'
    if not scripts.is_dir():
        return set()
    return {path.stem.lower() for path in scripts.rglob('*.pex')}


def attached_vmad(plugin: Path) -> list:
    """[(sig, edid, script, {prop_lower: fid}, {prop_lower: (kind, val)})] for every VMAD script in `plugin`."""
    rows = []
    for rec, _ in walk(plugin.read_bytes()):
        subs = list(subrecords(rec.body))
        vmad = next((data for tag, data in subs if tag == b'VMAD'), None)
        if not vmad:
            continue
        edid = next((data.rstrip(b'\0').decode('latin1') for tag, data in subs if tag == b'EDID'), f'{rec.form_id:08X}')
        for script, objs, vals in vmad_scripts(rec.sig, vmad):
            rows.append((rec.sig, edid, script, {k.lower(): v for k, v in objs.items()},
                         {k.lower(): v for k, v in vals.items()}))
    return rows


def master_script_pool(plugin: Path, extra_dirs: list) -> set:
    """Lowercase `.pex` stems available from `plugin`, its masters' archives, loose folders and `extra_dirs`."""
    pool = ba2_scripts(plugin.parent, plugin.stem) | loose_scripts(plugin.parent)
    search_dirs = [plugin.parent, *extra_dirs]
    for opt_dir in stamp_options(plugin).get('--plugin-dirs', []):
        candidate = Path(opt_dir)
        if candidate.is_dir():
            search_dirs.append(candidate)
    for folder in search_dirs:
        pool |= loose_scripts(folder)
        for master in file_masters(plugin):
            pool |= ba2_scripts(folder, Path(master).stem)
    return pool


# ---------------------------------------------------------------------------
#  Individual checks
# ---------------------------------------------------------------------------


def check_stamp(plugin: Path) -> list:
    """Errors when `plugin`'s build stamp is missing or not finished."""
    stamp = stamp_path(plugin)
    if not stamp.is_file():
        return [f'missing build stamp ({stamp.name})']
    try:
        data = json.loads(stamp.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return [f'unreadable build stamp: {exc}']
    status = data.get('status')
    if status != 'finished':
        return [f'build stamp status is {status!r} (expected finished)']
    return []


def check_missing_pex(rows: list, pool: set) -> list:
    """Sorted list of attached VMAD scripts missing from `pool`."""
    missing = set()
    for _sig, edid, script, _objs, _vals in rows:
        low = script.lower()
        if low.startswith(BUILTIN_PREFIXES):
            continue
        if low not in pool:
            missing.add(f'{script} (on {edid})')
    return sorted(missing)


def _is_optional_prop(script: str, name: str, kind: str) -> bool:
    """Whether property `name` of type `kind` on `script` is expected to stay unfilled in VMAD."""
    low_kind = kind.lower().rstrip('[]')
    low_name = name.lower()
    if low_kind in VALUE_TYPES or low_name.startswith(UDF_SKIP_PREFIXES):
        return True
    if any(name.startswith(pref) for pref in OPTIONAL_PROPERTIES):
        return True
    if (script.lower(), low_name) in OPTIONAL_SCRIPT_PROPERTIES:
        return True
    return low_kind == 'objectreference' and low_name.endswith('udf')


def check_host_properties(plugin: Path, rows: list, stage: Path) -> list:
    """Unfilled required Auto object properties on ScriptRunner and TES4Host_* quests."""
    if not stage.is_dir():
        return []
    psc_by_lower = {p.stem.lower(): p for p in stage.glob('*.psc')}
    findings = []
    for sig, edid, script, objs, vals in rows:
        if sig != b'QUST' or not edid.lower().startswith(HOST_QUEST_PREFIXES):
            continue
        psc = psc_by_lower.get(script.lower())
        if psc is None:
            continue
        filled = set(objs) | set(vals)
        for kind, name, rest in PROP_RE.findall(psc.read_text(encoding='utf-8', errors='replace')):
            tokens = rest.lower().split()
            if 'auto' not in tokens or '=' in rest or _is_optional_prop(script, name, kind):
                continue
            if name.lower() not in filled:
                findings.append(f'{edid}.{script}: unfilled {kind} {name}')
    return sorted(findings)


def check_ini_files(plugin: Path, stage: Path) -> tuple:
    """(missing_own, missing_external, found_inis) for GetINI* calls in `stage` against `<mod>/Config/`."""
    if not stage.is_dir():
        return [], [], []
    referenced = {}
    for psc in stage.glob('*.psc'):
        text = psc.read_text(encoding='utf-8', errors='replace')
        for match in INI_CALL.finditer(text):
            rel = match.group(1).replace('\\\\', '/').replace('\\', '/')
            owner = (match.group(2) or '').strip()
            is_own = (not owner or owner.lower() == plugin.name.lower()) and (
                Path(rel).stem.lower() == plugin.stem.lower() or owner.lower() == plugin.name.lower())
            referenced[rel] = referenced.get(rel, False) or is_own
    missing_own, missing_ext, found = [], [], []
    for rel in sorted(referenced, key=str.lower):
        if (plugin.parent / 'Config' / rel).is_file() or (plugin.parent / rel).is_file():
            found.append(rel)
        elif referenced[rel]:
            missing_own.append(rel)
        else:
            missing_ext.append(rel)
    return missing_own, missing_ext, found


def marker_summary(stage: Path, top: int = 8) -> dict:
    """Counts of staged .psc files, ;NE:/;TODO: lines, and top remaining commands in `stage`."""
    if not stage.is_dir():
        return {'psc': 0, 'markers': 0, 'top': []}
    counts = collections.Counter()
    psc_count = 0
    for psc in stage.glob('*.psc'):
        psc_count += 1
        for line in psc.read_text(encoding='utf-8', errors='replace').splitlines():
            match = NE_MARKER.search(line)
            if not match:
                continue
            cmd = NE_CMD.search(match.group(1))
            counts[cmd.group(1) if cmd else match.group(1)[:32]] += 1
    return {'psc': psc_count, 'markers': sum(counts.values()), 'top': counts.most_common(top)}


# ---------------------------------------------------------------------------
#  Audit entry point
# ---------------------------------------------------------------------------


def audit_plugin(plugin: Path, extra_dirs: list = (), strict: bool = False) -> dict:
    """Run all Tier 1 static checks on built `plugin` and return a structured report dict."""
    plugin = Path(plugin)
    stage = stage_dir(plugin.parent)
    rows = attached_vmad(plugin) if plugin.is_file() else []
    pool = master_script_pool(plugin, list(extra_dirs)) if plugin.is_file() else set()
    own_pex = ba2_scripts(plugin.parent, plugin.stem) | loose_scripts(plugin.parent)
    stamp_errs = check_stamp(plugin)
    missing_pex = check_missing_pex(rows, pool)
    unfilled_props = check_host_properties(plugin, rows, stage)
    missing_inis, missing_ext_inis, found_inis = check_ini_files(plugin, stage)
    staged_uncompiled = sorted(p.stem for p in stage.glob('*.psc')
                               if p.stem.lower() not in pool) if stage.is_dir() else []
    markers = marker_summary(stage)
    ok = not (stamp_errs or missing_pex or missing_inis or staged_uncompiled or (strict and unfilled_props))
    return {
        'plugin': plugin.name,
        'path': str(plugin),
        'ok': ok,
        'own_pex': len(own_pex),
        'staged_psc': markers['psc'],
        'stamp_errors': stamp_errs,
        'missing_pex': missing_pex,
        'staged_uncompiled': staged_uncompiled,
        'unfilled_host_properties': unfilled_props,
        'missing_inis': missing_inis,
        'missing_external_inis': missing_ext_inis,
        'found_inis': found_inis,
        'ne_markers': markers['markers'],
        'top_ne': markers['top'],
    }


def format_report(report: dict) -> str:
    """Human-readable summary of one `audit_plugin` result."""
    status = 'PASS' if report['ok'] else 'FAIL'
    lines = [f"[{status}] {report['plugin']} (pex={report['own_pex']}, staged_psc={report['staged_psc']}, "
             f"inis={len(report['found_inis'])}, ne={report['ne_markers']})"]
    for sev, label, key in (('ERROR', 'stamp', 'stamp_errors'), ('ERROR', 'missing .pex', 'missing_pex'),
                            ('ERROR', 'uncompiled staged .psc', 'staged_uncompiled'),
                            ('ERROR', 'missing Config INI', 'missing_inis'),
                            ('WARN', 'unfilled host props', 'unfilled_host_properties'),
                            ('WARN', 'missing external INI', 'missing_external_inis')):
        items = report[key]
        if items:
            sample = ', '.join(items[:6]) + (f' (+{len(items) - 6} more)' if len(items) > 6 else '')
            lines.append(f'  {sev} {label} ({len(items)}): {sample}')
    if report['top_ne']:
        lines.append('  info ;NE: top: ' + ', '.join(f'{k}={v}' for k, v in report['top_ne']))
    return '\n'.join(lines)


def main(argv=None) -> int:
    """Audit one or more built mod plugins and exit 1 on any static defect."""
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('plugins', nargs='+', type=Path, help='Built FO4 mod plugin(s) (.esp/.esm/.esl)')
    ap.add_argument('--hotfix', type=Path, action='append', default=[], help='Hotfix mod folder(s) with loose .pex')
    ap.add_argument('--plugin-dirs', type=Path, nargs='*', default=[], help='Extra master mod folders')
    ap.add_argument('--strict', action='store_true', help='Also fail on unfilled ScriptRunner/TES4Host properties')
    ap.add_argument('--json', action='store_true', help='Print JSON instead of text summary')
    args = ap.parse_args(argv)
    extra = [*args.hotfix, *args.plugin_dirs]
    reports = [audit_plugin(p, extra, strict=args.strict) for p in args.plugins]
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        print('\n'.join(format_report(r) for r in reports))
    return 0 if all(r['ok'] for r in reports) else 1


if __name__ == '__main__':
    sys.exit(main())
