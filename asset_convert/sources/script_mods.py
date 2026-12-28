"""The plugin a New Vegas mod made only of ScriptRunner files (`NVSE\\Plugins\\Scripts\\*.txt`) is imported with: a
header and its masters, no records. Everything after the import needs a plugin to name the mod by.

See: docs/commentary/asset_convert_mod_ingest.md#script-mods
"""

import re
import struct
from pathlib import Path

from asset_convert.sources import source_registry

#: The game whose script extender runs loose script files, and its DLC in load order.
GAME = 'FalloutNV.esm'
DLC = ('DeadMoney.esm', 'HonestHearts.esm', 'OldWorldBlues.esm', 'LonesomeRoad.esm', 'GunRunnersArsenal.esm')
#: Where JIP LN looks for the files it runs, a payload path in lower case, and the names it takes.
_RUN_FILE = re.compile(r'nvse/plugins/scripts/(?:gr|ln|gl)_[^/]*\.txt')
#: Any script file a mod carries, in lower case: those and the functions they load by path, a `.gek` in any folder.
_SCRIPT_FILE = re.compile(r'nvse/(?:(?:plugins/scripts|user_defined_functions)/.*\.txt|.*\.gek)')
#: What in a script is no name: comments and strings.
_NOT_CODE = re.compile(rb';[^\n]*|"[^"\n]*"')
#: The shortest EditorID counted as a use of a DLC: shorter ones are also variable names.
_NAME = re.compile(rb'\w{4,}')
_EDITOR_ID = re.compile(rb'^EditorID=(\w{4,})', re.M)
#: HEDR's version in New Vegas plugins, the first object id free for new records, and the header's form version.
_VERSION, _FIRST_ID, _FORM_VERSION = 1.34, 0x800, 15


def runs_scripts(paths) -> bool:
    """Whether one of payload `paths` is a file ScriptRunner runs."""
    return any(_RUN_FILE.fullmatch(path.lower()) for path in paths)


def plugin_name(label: str) -> str:
    """The plugin name of the script-only mod `label`."""
    return f'{source_registry.sanitize_folder(label)}.esp'


def masters(payload: Path, export_dir) -> list:
    """The game, then each exported DLC the script files in `payload` name a record of."""
    words = set()
    for path in Path(payload).rglob('*'):
        if path.is_file() and _SCRIPT_FILE.fullmatch(path.relative_to(payload).as_posix().lower()):
            words.update(_NAME.findall(_NOT_CODE.sub(b' ', path.read_bytes()).lower()))
    if not words:
        return [GAME]
    words -= _editor_ids(export_dir, GAME)
    return [GAME, *(name for name in DLC if words & _editor_ids(export_dir, name))]


def _editor_ids(export_dir, plugin: str) -> set:
    """Every EditorID in `plugin`'s export, in lower case; empty when it has none."""
    found = set()
    for path in source_registry.record_dir(export_dir, plugin).glob('*.txt'):
        found.update(name.lower() for name in _EDITOR_ID.findall(path.read_bytes()))
    return found


def _subrecord(tag: bytes, data: bytes) -> bytes:
    """One subrecord."""
    return tag + struct.pack('<H', len(data)) + data


def header(names: list) -> bytes:
    """A New Vegas plugin with masters `names` and no records."""
    body = _subrecord(b'HEDR', struct.pack('<fII', _VERSION, 0, _FIRST_ID)) + _subrecord(b'CNAM', b'\0')
    for name in names:
        body += _subrecord(b'MAST', name.encode('ascii') + b'\0') + _subrecord(b'DATA', bytes(8))
    return b'TES4' + struct.pack('<IIIIHH', len(body), 0, 0, 0, _FORM_VERSION, 0) + body
