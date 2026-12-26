"""A master's lines the plugin records again, as voice files of the masters' own INFOs.

FO3/FNV file a recording under the plugin holding its INFO, so a mod gives a master's line another voice by shipping
`sound/voice/<master>/<voice type>/<file>` itself, whether it holds the INFO or not. FO4 finds a line the same way,
so each of the master's INFOs saying it gets the new recording under `Sound/Voice/<master>/` in the plugin's archive,
which loads after the master's.

See: docs/fork/fo4_plugin_layout.md#dlc-voice
"""

import collections
from pathlib import Path

from fo4_import.spike import voice
from fo4_import.spike.conversation import part
from fo4_import.spike.line_edits import LINE_KEY, master_infos, parts
from fo4_import.spike.voice_types import fnv_voice_types, fo4_name


def jobs(builder, export_dir: Path, data_dir: Path, root: Path) -> dict:
    """{master plugin: its voice.jobs under `root`} of the masters' lines the plugin's export records again; none for
    a master built into `data_dir` too, whose own recordings `root` stages."""
    folders = voice.own_again(export_dir)
    kinds = {edid.lower(): fo4_name(edid) for edid, _ in fnv_voice_types().values()}
    voices = [(pairs, kinds[kind]) for kind, pairs in sorted(folders.items()) if kind in kinds]
    again = {f'{fid:08X}' for pairs, _ in voices for fid, _ in voice.index_recordings(pairs)}
    return {plugin: found for plugin, lines in _said(builder, again).items() if not (Path(data_dir) / plugin).exists()
            if (found := voice.jobs(lines, voices, root, plugin))}


def _said(builder, again: set) -> dict:
    """{master plugin: [(its INFO, the FNV line, or the part of it, that says)]} of FNV lines `again`."""
    out, masters = collections.defaultdict(list), builder.writer.masters
    if not again:
        return out
    known = {rec['FormID'].upper(): rec for rec in (*builder.say.outside, *builder.say.lines.values())}
    for fid, key in master_infos(builder):
        line = LINE_KEY.match(key)
        rec = known.get(line[1]) if line and line[1] in again else None
        if rec and int(line[2]) <= parts(rec):
            out[masters[fid >> 24]].append((fid, part(rec, int(line[2]))))
    return out
