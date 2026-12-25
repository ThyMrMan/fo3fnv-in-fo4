"""Where Fallout 4 and its Creation Kit tools are installed (detected by core.game_dirs, else Steam's default
Windows folder), and the source plugin a build reads fields its export lacks from (FalloutNV.esm until use_source
names another: Fallout3.esm, a DLC). A source with a master (an FNV DLC on FalloutNV.esm) is read with it:
source_walk() yields the source's records, then the master's it does not override.

See: docs/fork/fo4_gui.md#cross-platform
"""

import functools
import mmap
import re
import struct
from pathlib import Path

from core.game_dirs import find
from fo4_import.base.ba2 import Archives
from fo4_import.pipeline.master_plugin import renumbered
from fo4_import.pipeline.master_space import identity
from record_convert.base.plugin_reader import subrecords, walk

#: Steam's default Windows library, used when detection finds nothing.
STEAM_COMMON = Path(r'C:\Program Files (x86)\Steam\steamapps\common')
FALLOUT4_DIR = find('fallout4') or STEAM_COMMON / 'Fallout 4'
FALLOUT4_ESM = FALLOUT4_DIR / 'Data' / 'Fallout4.esm'
FALLOUTNV_ESM = (find('falloutnv') or STEAM_COMMON / 'Fallout New Vegas') / 'Data' / 'FalloutNV.esm'
#: A plugin file's header: its record header size.
HEADER = 24
#: The game's language when the install names none, as its archives spell it (`DLCRobot - Voices_en.ba2`).
LANGUAGE = 'en'
#: The plugin the running build converts (use_source).
_SOURCE = {'plugin': FALLOUTNV_ESM, 'masters': ()}


@functools.cache
def game_language(game_dir: Path = FALLOUT4_DIR) -> str:
    """sLanguage of `game_dir`'s Fallout4_Default.ini, which Steam writes for the installed language; LANGUAGE
    without one. The game loads a plugin's voices from `<plugin> - Voices_<it>.ba2`.
    See: docs/fork/fo4_build_speed.md#voices-archive
    """
    try:
        text = (Path(game_dir) / 'Fallout4_Default.ini').read_text(encoding='cp1252', errors='replace')
    except OSError:
        return LANGUAGE
    found = re.search(r'(?im)^[ \t]*sLanguage[ \t]*=[ \t]*(\w+)', text)
    return found.group(1) if found else LANGUAGE


def use_source(plugin: Path, masters: tuple = ()) -> None:
    """Read `plugin` as the source; `masters`: (file, FormID map, game), newest first."""
    _SOURCE['plugin'], _SOURCE['masters'] = Path(plugin), tuple((Path(f), tuple(m), g) for f, m, g in masters)


def source_esm() -> mmap.mmap:
    """The bytes of the plugin the build converts (use_source), mapped (_read)."""
    return _read(_SOURCE['plugin'])


def mapped(path: Path) -> mmap.mmap:
    """The file at `path`, mapped read-only: no committed memory.
    See: docs/fork/fo4_build_resources.md#mapped-plugins
    """
    with open(path, 'rb') as f:
        return mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)


@functools.cache
def _read(path: Path) -> mmap.mmap:
    """mapped(), once a run."""
    return mapped(path)


def fallout4_esm() -> mmap.mmap:
    """Fallout4.esm's bytes, mapped once a run (_read)."""
    return _read(FALLOUT4_ESM)


@functools.cache
def game_archives() -> Archives:
    """Fallout 4's own archives, indexed once a process.
    See: docs/fork/fo4_build_speed.md#items-archives
    """
    return Archives(FALLOUT4_DIR / 'Data')


def masters_of(data: bytes) -> list:
    """A plugin's master file names, from its file header."""
    size = struct.unpack_from('<I', data, 4)[0]
    return [body.rstrip(b'\0').decode('cp1252') for sig, body in subrecords(data[HEADER:HEADER + size])
            if sig == b'MAST']


def file_masters(path: Path) -> list:
    """A plugin file's master names, read from its header record only."""
    with open(path, 'rb') as f:
        head = f.read(HEADER)
        return masters_of(head + f.read(struct.unpack_from('<I', head, 4)[0]))


def source_stack() -> list:
    """The bytes of the source plugin, then of use_source's masters newest first, each in the source's FormID
    numbering (master_plugin). Without them, the one master beside it, which must have none of its own.
    See: docs/fork/fo4_plugin_layout.md#multi-master
    """
    plugin = _SOURCE['plugin']
    if _SOURCE['masters']:
        return [_read(plugin), *(_master(*source) for source in _SOURCE['masters'])]
    names = masters_of(_read(plugin))
    stack = [_read(plugin)] + [_read(plugin.parent / n) for n in names]
    if len(names) > 1 or any(masters_of(raw) for raw in stack[1:]):
        raise SystemExit(f'{plugin.name}: a source with several masters needs them named (use_source)')
    return stack


@functools.cache
def _master(path: Path, mapping: tuple, game: str) -> bytes:
    """Master file `path`'s bytes through FormID map `mapping`."""
    raw = _read(path)
    return raw if not mapping or identity(mapping) else renumbered(raw, mapping, game)


def plugin_walk(plugin: 'bytes | None', *sigs: bytes, bodies=None):
    """walk() of plugin bytes `plugin`; of the source stack (source_walk) when None."""
    return walk(plugin, *sigs, bodies=bodies) if plugin is not None else source_walk(*sigs, bodies=bodies)


def source_walk(*sigs: bytes, bodies=None, skip: int = 0):
    """walk() over the source stack (source_stack) after its first `skip` plugins (`skip` 1: as the newest master
    reads it): each FormID once, the newest version first."""
    seen = set()
    for raw in source_stack()[skip:]:
        for rec, stack in walk(raw, *sigs, bodies=bodies):
            if rec.form_id not in seen:
                seen.add(rec.form_id)
                yield rec, stack
