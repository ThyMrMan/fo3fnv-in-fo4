"""Attach a mod's synthesized JIP ScriptRunner quest (`F3NVScriptRunner_<stem>`) and copy its `Config\\*.ini` files.

When `script_convert.script_runner` converted loose `NVSE\\Plugins\\Scripts\\{gr,ln,gl}_*.txt` files into a Quest
script for a non-vanilla mod, `write` creates a deterministic start-game-enabled `QUST` record attaching that script
with all of its properties filled, and copies any mod `Config\\*.ini` files into `<data_dir>\\Config\\` so
`F3NV_Extender.GetINIFloat` / `FileExists` find them at run time. A record only such a file names is made too
(`make_named`).
See: docs/fork/nvse_script_language.md
"""

import re
import shutil
from pathlib import Path

from fo4_import.base.source import plugin_name, plugin_stem
from fo4_import.base.support_records import pack_script_quest
from fo4_import.base.vmad import quest_fragments
from fo4_import.spike import mcm_bridge, name_tables
from fo4_import.spike.script import prefix
from script_convert.constants import papyrus_script_name
from script_convert.script_runner import is_vanilla_plugin, mod_dirs, script_edid

#: derive_formid site for the ScriptRunner bootstrap quest.
SITE = 'FNV script runner'
#: A config file setting whose value is one name.
_NAME_SETTING = re.compile(r'^[^;=\[\r\n]+=[ \t]*([A-Za-z]\w{2,})[ \t]*(?:;.*)?$', re.M)


def _config_dir(root: Path) -> 'Path | None':
    """Case-insensitive `Config` directory directly under `root`, or None."""
    if not root.is_dir():
        return None
    return next((p for p in root.iterdir() if p.is_dir() and p.name.lower() == 'config'), None)


def config_inis(export_dir: Path) -> dict:
    """{path under `Config`: file} of a non-vanilla mod's `Config\\*.ini` files."""
    try:
        plugin = plugin_name(export_dir)
    except SystemExit:
        return {}
    found = {}
    if is_vanilla_plugin(plugin):
        return found
    for base in mod_dirs(export_dir):
        cfg = _config_dir(Path(base))
        if not cfg:
            continue
        for src in sorted(cfg.rglob('*.ini'), key=lambda p: str(p).lower()):
            if src.is_file():
                found.setdefault(str(src.relative_to(cfg)).lower(), (src.relative_to(cfg), src))
    return dict(found.values())


def copy_inis(export_dir: Path, data_dir: Path) -> int:
    """Copy a non-vanilla mod's `Config\\*.ini` files into `data_dir / 'Config'`; how many copied."""
    inis = config_inis(export_dir)
    for rel, src in inis.items():
        dst = data_dir / 'Config' / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return len(inis)


def make_named(builder) -> int:
    """Make the records the mod's INI files name as settings, when its scripts look records up by name: a sound or
    weapon nothing else uses is left out of the build. How many names have one.
    See: docs/fork/nvse_script_language.md#config-names
    """
    if not name_tables.looks_up(builder.scripts.dir):
        return 0
    texts = [src.read_text(encoding='cp1252', errors='replace') for src in config_inis(builder.export_dir).values()]
    names = {name.lower() for text in texts for name in _NAME_SETTING.findall(text)}
    return sum(1 for name in sorted(names) if builder.scripts.by_name(name))


def write(builder, data_dir: Path) -> int:
    """Write the mod's ScriptRunner start-game QUST when its converted script exists, copy mod INIs, and generate
    FO4 MCM config files from any FNV MCM Extender JSONs; 1 or 0."""
    builder.counts['mod Config INI files installed'] = copy_inis(builder.export_dir, data_dir)
    try:
        plugin = plugin_name(builder.export_dir)
    except SystemExit:
        return 0
    if is_vanilla_plugin(plugin):
        return 0
    builder.counts['mod MCM config files installed'] = mcm_bridge.install(builder.export_dir, data_dir, plugin, builder)
    if not builder.scripts.dir:
        return 0
    edid = script_edid(plugin)
    script_name = papyrus_script_name(edid, prefix())
    if not (builder.scripts.dir / f'{script_name}.psc').exists():
        return 0
    props = builder.scripts.properties(script_name)
    vmad = quest_fragments('', [], scripts=[(script_name, props, {})])
    fid = builder.writer.derive_formid(SITE, plugin_stem(builder.export_dir))
    builder.writer.add_record('QUST', pack_script_quest(fid, f'FNV_{edid}', vmad))
    builder.scripts.used.append(script_name)
    return 1
