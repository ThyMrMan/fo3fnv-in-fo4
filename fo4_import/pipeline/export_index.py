"""The export, each type file parsed once a run and shared by every reader.

An export whose plugin has masters (an FNV DLC on FalloutNV.esm, a mod on it and the DLCs; `_HEADER.txt` lists
them all as `Master[i]`) is read with theirs: a type's records are the plugin's own, then each master's own it
does not override (by FormID), the last master first, each renumbered into the plugin's FormID numbering
(master_space), so every reference into a master resolves.

See: docs/fork/fo4_pipeline.md#skeleton
See: docs/fork/fo4_plugin_layout.md#dlc
"""

import functools
import os
import re
import struct
from pathlib import Path

from asset_convert import paths as data_paths
from core.plugin_masters import index_order
from core.shared_names import parted_names
from fo4_import.base.source import GAME_PLUGINS, asset_dirs, plugin_name, record_dir, source_plugin
from fo4_import.pipeline.master_space import byte_map, identity, renumber, renumber_record
from record_convert.base.text_reader import parse_export_file, parse_file_range, record_heads

#: A `_HEADER.txt` master line.
MASTER_LINE = re.compile(r'^Master\[\d+\]=(.+)$')
#: Record flags: Deleted, and the Initially Disabled a deleted master reference is placed with instead.
DELETED, DISABLED = 0x20, 0x800
#: Placed types a plugin's deletion of its master's record undeletes and disables (dlc-deleted).
PLACED = frozenset({'REFR', 'ACHR', 'ACRE', 'PGRE', 'PMIS', 'PBEA', 'PFLA', 'PCBE'})
#: Environment variable naming asset overlay folders (os.pathsep-separated), searched before every export.
OVERLAY_ENV = 'F3NV_OVERLAYS'
#: Folder of the textures we draw ourselves (tree cards), each under its FNV path (texture_file).
DRAWN = data_paths.FO4_CACHE / 'object_lod' / 'billboards'
#: Export type -> the end of each field name holding FO3/FNV script text (stage, terminal item, package, perk entry).
SCRIPT_FIELDS = {'SCPT': ('SCTX',), 'INFO': ('ResultScript', 'ResultScriptEnd'), 'QUST': ('ResultScript',),
                 'PACK': ('.Script',), 'TERM': ('.Script',), 'PERK': ('.ScriptText',)}
#: FNV INFO DATA.Flags2 bits: said only to a listener of low Intelligence, only to one of high.
LOW_INTELLIGENCE, HIGH_INTELLIGENCE = 0x10, 0x20
#: The GMST holding the highest low Intelligence, and the program's own value of it.
LOW_SETTING, LOW_DEFAULT = 'iDialogueDummySpeakThisIntOrBelow', 4
#: CTDA type bytes `<=` and `>`; function GetActorValue; its Intelligence; run on a reference, the player.
AT_MOST, ABOVE, GET_ACTOR_VALUE, INTELLIGENCE, ON_REFERENCE, PLAYER = 0xA0, 0x40, 14, 9, 2, 0x14


@functools.cache
def _parsed(path: str) -> tuple:
    """Every record in the export file at `path` (() for none), parsed once; a line with its Intelligence test."""
    recs = tuple(parse_export_file(path))
    if Path(path).name != 'INFO.txt' or not any(map(_intelligence_bits, recs)):
        return recs
    most = setting(Path(path).parent, LOW_SETTING, LOW_DEFAULT)
    return tuple(intelligence_tested(rec, most) if _intelligence_bits(rec) else rec for rec in recs)


def _intelligence_bits(rec: dict) -> int:
    """The Intelligence bits of FNV line `rec`'s flags."""
    return int(rec.get('DATA.Flags2', 0) or 0) & (LOW_INTELLIGENCE | HIGH_INTELLIGENCE)


def intelligence_tested(rec: dict, most: float) -> dict:
    """A copy of flagged line `rec` whose first condition is its flag's: the player's Intelligence at most `most`
    (low) or above it (high).
    See: docs/fork/fo4_pipeline.md#intelligence-lines
    """
    conds = [value for key, value in rec.items() if key.startswith('Condition[')]
    conds[:0] = [struct.pack('<B3xf5I', kind, most, GET_ACTOR_VALUE, INTELLIGENCE, 0, ON_REFERENCE, PLAYER).hex()
                 for bit, kind in ((LOW_INTELLIGENCE, AT_MOST), (HIGH_INTELLIGENCE, ABOVE)) if _intelligence_bits(rec) & bit]
    rest = {key: value for key, value in rec.items() if not key.startswith('Condition[')}
    return {**rest, **{f'Condition[{i}].Raw': raw for i, raw in enumerate(conds)}, 'ConditionCount': str(len(conds))}


@functools.cache
def master_names(export_dir: str) -> tuple:
    """The master file names `export_dir`'s _HEADER.txt lists, in order."""
    header = Path(export_dir) / '_HEADER.txt'
    lines = header.read_text(encoding='utf-8').splitlines() if header.is_file() else []
    return tuple(m.group(1).strip() for m in map(MASTER_LINE.match, lines) if m)


@functools.cache
def export_masters(export_dir: str) -> tuple:
    """The export folders of `export_dir`'s plugin's masters, in its order; raise for one not exported."""
    folders = tuple(str(record_dir(export_dir, name)) for name in master_names(export_dir))
    missing = [f for f in folders if not Path(f).is_dir()]
    if missing:
        raise SystemExit(f'{Path(export_dir).name}: export its masters first: {missing}')
    return folders


@functools.cache
def _layered(export_dir: str, sig: str) -> tuple:
    """_layer() of the plugin's own records and its masters' (master_records), each quest with a name of its own
    (parted_names)."""
    recs = _layer(sig, (own_records(export_dir, sig), *(master_records(export_dir, f, sig)
                                                        for f in reversed(export_masters(export_dir)))))
    if sig != 'QUST':
        return recs
    parted = parted_names({r['FormID']: r['EditorID'] for r in recs if r.get('EditorID')})
    return tuple({**r, 'EditorID': parted[r['FormID']]} if r['FormID'] in parted else r for r in recs)


def _layer(sig: str, layers: tuple) -> tuple:
    """Type `sig`'s records of `layers` (the plugin's, then each master's in its numbering, the last master first),
    each FormID once (the newest); one the plugin deletes is gone, but a master's placed reference stays, disabled
    (FO4 mishandles a deleted master reference).
    See: docs/fork/fo4_plugin_layout.md#dlc-deleted
    """
    out, seen, deleted = [], set(), set()
    for depth, rec in ((depth, rec) for depth, layer in enumerate(layers) for rec in layer):
        fid = rec['FormID']
        if fid in deleted and sig in PLACED:
            deleted.discard(fid)
            out.append({**rec, 'RecordFlags': str(int(rec.get('RecordFlags', '0')) | DISABLED)})
        elif fid not in seen and depth < len(layers) - 1 and int(rec.get('RecordFlags', '0')) & DELETED:
            deleted.add(fid)
        elif fid not in seen:
            out.append(rec)
        seen.add(fid)
    return tuple(out)


@functools.cache
def master_records(export_dir: str, folder: str, sig: str) -> tuple:
    """_renumbered() own_records() of master export `folder`."""
    return _renumbered(export_dir, folder, own_records(folder, sig))


def oldest_first(export_dir, sig: str, recs: list) -> list:
    """`recs` (type `sig`, in `export_dir`'s view) where the oldest plugin holding each lists it: the masters' in
    their order, first master first, then the plugin's new ones as given; `recs` itself without masters.
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    folder, wanted = str(export_dir), {r['FormID'].upper() for r in recs}
    layers = [[r for r in master_records(folder, master, sig) if r['FormID'].upper() in wanted]
              for master in export_masters(folder)] if recs else []
    return _by_age(recs, layers)


def master_views(export_dir, sig: str, keep):
    """Yield for each master, oldest first, its `sig` records `keep` passes as its build reads them: its own over the
    masters before it (_layer), in oldest_first order.
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    folder, layers = str(export_dir), []
    for master in export_masters(folder):
        layers.append([r for r in master_records(folder, master, sig) if keep(r)])
        yield _by_age(_layer(sig, tuple(reversed(layers))), layers)


def _by_age(recs, layers: list) -> list:
    """`recs` where the first of `layers` (oldest first) holding each lists it; the others after, as given."""
    place = {}
    for fid in (r['FormID'].upper() for layer in layers for r in layer):
        place.setdefault(fid, len(place))
    return sorted(recs, key=lambda r: place.get(r['FormID'].upper(), len(place)))


def _renumbered(export_dir: str, folder: str, recs: tuple) -> tuple:
    """Records `recs` of master export `folder` in `export_dir`'s FormID numbering (master_space), without those of
    a master the plugin does not list, which it cannot name.
    See: docs/fork/fo4_plugin_layout.md#unlisted-masters
    """
    mapping, own = master_map(export_dir, folder), len(master_names(export_dir))
    if identity(mapping):
        return recs
    named = (rec for rec in recs if renumber(int(rec['FormID'], 16), mapping) >> 24 <= own)
    return tuple(renumber_record(rec, mapping, source_game(export_dir)) for rec in named)


class RecordFinder:
    """export_records(`export_dir`, `sig`) by their field `key` (the last record of a value wins), each parsed when
    asked for: for a large type of which a build reads a few (LAND).
    See: docs/fork/fo4_build_resources.md#land-by-cell
    """

    def __init__(self, export_dir, sig: str, key: str):
        """Find where every record stands."""
        self.export_dir, self.key, self.texts = str(export_dir), key, {}
        folders = (self.export_dir, *reversed(export_masters(self.export_dir)))
        self.places = {r[key]: r['Place'] for r in _layer(sig, [self._heads(f, sig) for f in folders])}

    def _heads(self, folder: str, sig: str) -> tuple:
        """What _layer() reads of `folder`'s records, each with its 'Place'."""
        path = str(Path(folder) / f'{sig}.txt')
        return self._numbered(folder, [{**head, 'Place': (folder, path, at)} for at, head
                                       in record_heads(path, ('FormID', 'RecordFlags', self.key))])

    def _numbered(self, folder: str, recs: list) -> tuple:
        """Records `recs` of export `folder` in the plugin's numbering."""
        return tuple(recs) if folder == self.export_dir else _renumbered(self.export_dir, folder, tuple(recs))

    def get(self, value: str, default=None) -> 'dict | None':
        """The record whose field is `value`, a new dict each call sharing its texts; `default` for none."""
        if value not in self.places:
            return default
        folder, path, at = self.places[value]
        rec, = self._numbered(folder, parse_file_range((path, at, at + 1)))
        return {k: self.texts.setdefault(v, v) if isinstance(v, str) else v for k, v in rec.items()}


@functools.cache
def master_map(export_dir: str, folder: str) -> tuple:
    """master_space.byte_map of master export `folder` to `export_dir`'s."""
    return byte_map(index_names(export_dir), plugin_name(folder), master_names(folder))


@functools.cache
def index_names(export_dir: str) -> tuple:
    """core.plugin_masters.index_order of `export_dir`, read once."""
    return tuple(index_order(export_dir))


def unlisted_masters(export_dir) -> tuple:
    """The masters `export_dir` inherits and does not list (index_names).
    See: docs/fork/fo4_plugin_layout.md#unlisted-masters
    """
    return index_names(str(export_dir))[len(master_names(str(export_dir))) + 1:]


def master_maps(export_dir, fo4_masters: list) -> dict:
    """{index in `fo4_masters`: master_map} of `export_dir`'s source masters."""
    folder, lower = str(export_dir), [m.lower() for m in fo4_masters]
    return {lower.index(plugin_name(m).lower()): master_map(folder, m) for m in export_masters(folder)}


def source_game(export_dir) -> str:
    """'fo3' for an export on Fallout3.esm, else 'fnv'."""
    return 'fo3' if root_export(export_dir).name.lower() == 'fallout3.esm' else 'fnv'


def plugin_sources(export_dir) -> tuple:
    """(plugin file, FormID map, game) of the plugin, then its masters newest first."""
    folder, game = str(export_dir), source_game(export_dir)
    masters = ((source_plugin(m), master_map(folder, m), game) for m in reversed(export_masters(folder)))
    return ((source_plugin(folder), (), game), *masters)


def export_records(export_dir, sig: str) -> tuple:
    """Type `sig`'s records in `export_dir`, its masters' behind them; shared, so callers never change them."""
    folder = str(export_dir)
    if export_masters(folder):
        return _layered(folder, sig)
    return _parsed(str(Path(folder) / f'{sig}.txt'))


def script_texts(export_dir) -> list:
    """Every script text (SCRIPT_FIELDS) in `export_dir`, its masters' too."""
    return [text for sig, ends in SCRIPT_FIELDS.items() for rec in export_records(export_dir, sig)
            for key, text in rec.items() if key.endswith(ends)]


@functools.cache
def script_words(export_dir) -> frozenset:
    """Every word of `export_dir`'s script_texts(), lowercase."""
    return frozenset(word.lower() for text in script_texts(export_dir) for word in re.findall(r'\w+', text))


def setting(export_dir, name: str, default):
    """GMST `name`'s value (masters' too), else `default`; float unless a str."""
    value = next((r.get('DATA.Value') for r in export_records(export_dir, 'GMST') if r.get('EditorID') == name), None)
    value = default if value is None else value
    return value if isinstance(default, str) else float(value)


def export_chain(export_dir) -> tuple:
    """asset_dirs(`export_dir`), then its masters' exports: a lookup's layer order."""
    if not (Path(export_dir) / '_HEADER.txt').is_file():
        return (Path(export_dir),)
    chain = (*asset_dirs(export_dir), *(f for m in export_masters(str(export_dir)) for f in export_chain(m)))
    return tuple(dict.fromkeys(chain))


@functools.cache
def _asset_chain(export_dir: str) -> tuple:
    """export_chain(), then, for a plugin with masters, the exports of its game's own plugins (GAME_PLUGINS) it
    leaves out: New Vegas finds a model in any archive it loads, not only its masters'.
    See: docs/fork/fo4_build_speed.md#faults
    """
    chain = export_chain(export_dir)
    if not export_masters(export_dir):
        return chain
    game = (record_dir(export_dir, name) for name in GAME_PLUGINS[source_game(export_dir)])
    return tuple(dict.fromkeys((*chain, *(folder for folder in game if folder.is_dir()))))


def asset_chain(export_dir) -> tuple:
    """_asset_chain(): an asset lookup's layer order (not records')."""
    return _asset_chain(str(export_dir))


def export_file(export_dir, *parts) -> Path:
    """`parts` in the first of overlays() and asset_chain() holding it (Layered.path).
    See: docs/fork/fo4_plugin_layout.md#dlc
    """
    return Layered((*overlays(), *asset_chain(export_dir)), *parts).path()


def texture_file(export_dir, rel: str) -> Path:
    """FNV texture `rel` (textures\\..., lowercase): export_file()'s, or ours (DRAWN) where no layer holds it.
    See: docs/fork/fo4_pipeline.md#tree-lod-drawn
    """
    parts = rel.replace('\\', '/').split('/')
    found, drawn = export_file(export_dir, *parts), DRAWN.joinpath(*parts)
    return drawn if not found.is_file() and drawn.is_file() else found


def replaced_file(export_dir, *parts) -> 'Path | None':
    """export_file()'s file's next layer down holding `parts`, or None."""
    found = [p for p in (Path(f).joinpath(*parts) for f in (*overlays(), *asset_chain(export_dir))) if p.exists()]
    return found[1] if len(found) > 1 else None


def overlays() -> tuple:
    """The asset overlay folders OVERLAY_ENV names, first searched first.
    See: docs/fork/fo4_plugin_layout.md#asset-overlays
    """
    return tuple(Path(p) for p in os.environ.get(OVERLAY_ENV, '').split(os.pathsep) if p)


class Layered:
    """A path under folders searched in order (a DLC's, then its masters'): joining it with / stays layered, file
    by file; using it (str, open, is_file, read_bytes...) uses the first folder's path that exists, else the
    first folder's."""

    def __init__(self, folders: tuple, *parts):
        """`parts` (a folder, then names) under each of `folders`."""
        self.folders, self.parts = tuple(folders), parts

    def __truediv__(self, rel) -> 'Layered':
        """`rel` under this path, still layered."""
        return Layered(self.folders, *self.parts, rel)

    def with_name(self, name: str) -> 'Layered':
        """`name` beside this path, in whichever folder has it."""
        return Layered(self.folders, Path(*self.parts).with_name(name))

    def paths(self) -> tuple:
        """Every folder's path, in order: what lists a folder looks in each."""
        return tuple(Path(f).joinpath(*self.parts) for f in self.folders)

    def path(self) -> Path:
        """The first folder's path that exists, else the first folder's."""
        paths = self.paths()
        return next((p for p in paths if p.exists()), paths[0])

    def __fspath__(self) -> str:
        """The resolved path."""
        return str(self.path())

    __str__ = __fspath__

    def __getattr__(self, name: str):
        """The resolved path's attribute; none for a dunder or before init."""
        if name.startswith('__') or 'folders' not in self.__dict__:
            raise AttributeError(name)
        return getattr(self.path(), name)


def asset_root(export_dir, *parts) -> Layered:
    """`parts` under `export_dir`, layered over asset_chain()."""
    return Layered(asset_chain(export_dir), *parts)


def own_records(export_dir, sig: str) -> tuple:
    """Type `sig`'s records the plugin holds: its own and its overrides."""
    return _parsed(str(Path(export_dir) / f'{sig}.txt'))


def held_types(export_dir) -> list:
    """The record types the plugin of `export_dir` holds, by its export files."""
    return sorted(p.stem for p in Path(export_dir).glob('*.txt') if not p.stem.startswith('_'))


def root_export(export_dir) -> Path:
    """The masterless export under `export_dir`'s master chain: its game."""
    masters = export_masters(str(export_dir))
    return root_export(masters[0]) if masters else Path(export_dir)
