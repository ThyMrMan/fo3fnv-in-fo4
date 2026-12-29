"""The statics a plugin's masters already made, used as their builds made them.

A plugin with masters places its masters' statics by the hundred. Making each again converts, stages and checks its
mesh, and the record is then dropped as the master's (master_overrides.drop_unchanged). A static the plugin does not
hold, whose model, LOD model and textures it finds where the last master holding it found them, comes out as that
master wrote it: its FormID is all the build needs. One with a file from anywhere else (a mod's own mesh or texture
under the master's path) is made as before, so that file ships; so is a Has Tree LOD static, whose card is picked from
atlases and billboards, and one with a looping sound, whose record has no LOD meshes to read back.

See: docs/fork/fo4_build_speed.md#master-bases
"""

import functools
import re
from pathlib import Path

from fo4_import.base.source import asset_dirs
from fo4_import.nif.convert_static import texture_source
from fo4_import.pipeline.export_index import export_file, export_masters, master_records, overlays, own_records
from fo4_import.spike.object_lod import HAS_TREE_LOD
from fo4_import.spike.sounds import looping_sounds

#: FNV base types used as the master made them: their records depend on nothing but their own files and sounds.
TYPES = frozenset({'STAT', 'MSTT'})
#: The end of a texture path in a NIF's lowercase bytes, the path up to such an end, and the most bytes one takes.
ENDING, TEXTURE, LONGEST = re.compile(rb'\.dds'), re.compile(rb'[\w \\/.()&+\'-]+\Z'), 260


class MasterBases:
    """Which FNV bases the plugin exported at `export_dir` takes from its masters."""

    def __init__(self, export_dir: Path):
        """Nothing looked at yet (master_bases() keeps one a plugin)."""
        self.export_dir, self.holders, self.same = Path(export_dir), {}, {}

    def takes(self, sig: str, rec: dict) -> bool:
        """Whether FNV base `rec` of type `sig` comes out as the last master holding it made it."""
        if sig not in TYPES or overlays():
            return False
        if int(rec.get('RecordFlags', 0)) & HAS_TREE_LOD or int(rec['FormID'], 16) in looping_sounds():
            return False
        holder = self._holders(sig).get(rec['FormID'].upper())
        return holder not in (None, self.export_dir) and \
            self._files_same(holder, rec.get('Model.MODL', '').replace('/', '\\').lower())

    def _holders(self, sig: str) -> dict:
        """{FNV FormID: export folder of the last plugin holding it} of the plugin's and its masters' `sig` records."""
        if sig not in self.holders:
            found, here = self.holders.setdefault(sig, {}), str(self.export_dir)
            for folder in export_masters(here):
                found.update(dict.fromkeys((r['FormID'].upper() for r in master_records(here, folder, sig)), Path(folder)))
            found.update(dict.fromkeys((r['FormID'].upper() for r in own_records(self.export_dir, sig)), self.export_dir))
        return self.holders[sig]

    def _files_same(self, holder: Path, rel: str) -> bool:
        """Whether model `rel`, its `_lod.nif` and every texture the two name are the files `holder`'s build read."""
        if not rel:
            return False
        if (holder, rel) not in self.same:
            models = [('meshes', name) for name in (rel, f'{rel[:-4]}_lod.nif')]
            found = [self._file(holder, *parts) for parts in models]
            self.same[holder, rel] = found[0] is not None and False not in found and all(
                self._file(holder, texture) is not False
                for path in found if path for texture in textures(path))
        return self.same[holder, rel]

    def _file(self, holder: Path, *parts) -> 'Path | bool | None':
        """The file of `parts` both this build and `holder`'s read; None when neither has it, False when they differ."""
        key = holder, *parts
        if key not in self.same:
            mine, theirs = (export_file(folder, *parts) for folder in (self.export_dir, holder))
            here = mine.is_file()
            self.same[key] = (mine if mine == theirs else False) if here else None if not theirs.is_file() else False
        return self.same[key]


@functools.cache
def master_bases(export_dir: str) -> MasterBases:
    """The MasterBases of the plugin exported at `export_dir`, one a run."""
    return MasterBases(Path(export_dir))


@functools.lru_cache(maxsize=4096)
def textures(path: Path) -> frozenset:
    """The textures (as export_file takes them) the FNV NIF at `path` names."""
    raw = path.read_bytes().lower()
    names = {TEXTURE.search(raw, max(0, end.start() - LONGEST), end.end()).group() for end in ENDING.finditer(raw)}
    return frozenset(texture_source(name.decode('latin-1').strip()).replace('\\', '/') for name in names)


@functools.cache
def brings(export_dir: str, rel: str) -> bool:
    """Whether the plugin of `export_dir` has file `rel` of its own."""
    return any((Path(folder) / rel).is_file() for folder in asset_dirs(export_dir))


def brings_any(export_dir, files, models=()) -> bool:
    """Whether the plugin of `export_dir` has one of `files` or `models` (paths under meshes) of its own, or a texture
    one of the models names; an asset overlay's build brings everything.
    See: docs/fork/fo4_build_speed.md#master-weapons
    """
    here, meshes = str(export_dir), [f'meshes/{rel}'.replace('\\', '/').lower() for rel in (*models, *files)]
    if overlays() or any(brings(here, rel) for rel in meshes):
        return True
    nifs = [export_file(here, *rel.split('/')) for rel in meshes[:len(models)]]
    return any(brings(here, rel) for nif in nifs if nif.is_file() for rel in textures(nif))
