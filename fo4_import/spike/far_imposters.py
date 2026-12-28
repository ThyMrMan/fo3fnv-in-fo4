"""FNV's far region imposters with nothing real behind them, and the ones a script plays: kept too.

The converter leaves a far region's imposters out because each copies something real that object LOD draws from
there: the Strip's skyline copies stand among its real buildings, which FNV marks Visible When Distant. Some DLC
views copy nothing (the Sierra Madre over the Villa, the Divide's far radio towers), so leaving them out leaves a
hole (backdrops). An imposter a script names is that script's own effect (Lonesome Road's explosions).

See: docs/fork/fo4_pipeline.md#far-imposters
"""

import collections
import functools

import numpy as np

from fo4_import.base.imposters import imposters
from fo4_import.nif.convert_static import NifFormat
from fo4_import.nif.lit_shapes import bounds, corners
from fo4_import.nif.outfit import fnv_nif
from fo4_import.pipeline.export_index import export_file, export_records, script_words
from fo4_import.spike.placement import place
from fo4_import.spike.scol import rotation

#: Base record types an imposter reference places.
BASES = ('STAT', 'ACTI', 'MSTT')
#: The FNV reference flag Visible When Distant: object LOD draws it.
DISTANT = 0x8000


@functools.cache
def mesh_box(export_dir, model: str) -> 'tuple | None':
    """(low, high) corners of FNV mesh `model`'s shapes; None without a mesh or shapes."""
    path = export_file(export_dir, 'meshes', model.replace('/', '\\').lower()) if model else None
    if path is None or not path.is_file():
        return None
    root = fnv_nif(path)
    boxes = [corners(b, root) for b in root.tree()
             if isinstance(b, NifFormat.NiTriBasedGeom) and b.data is not None and b.data.num_vertices]
    return bounds(boxes) if boxes else None


class Placed:
    """One reference of an export's worldspaces: its base, world, place and flags."""

    def __init__(self, ref: dict):
        """Read `ref`."""
        self.base, self.world = ref['NAME'], ref.get('ParentWRLD')
        (self.pos, turn), self.flags = place(ref), int(ref['RecordFlags'])
        self.turn, self.scale = rotation(turn), float(ref.get('XSCL.Scale', 1.0))

    def holds(self, box: tuple, points: np.ndarray) -> bool:
        """Whether one of world `points` lies in the mesh box `box` of this reference."""
        local = (points - np.array(self.pos)) @ self.turn / self.scale
        return bool(((local >= box[0]) & (local <= box[1])).all(1).any())


def _real(export_dir, listed: dict) -> tuple:
    """Of the references no region lists, {world: places of the Visible When Distant ones} and {(world, base): places
    of an imposter's base}; and the `listed` ones, {FormID: Placed}."""
    distant, same = collections.defaultdict(list), collections.defaultdict(list)
    refs = [r for r in export_records(export_dir, 'REFR') if r.get('ParentWRLD')]
    far = {fid: Placed(r) for r in refs if (fid := int(r['FormID'], 16)) in listed}
    bases = {p.base for p in far.values()}
    for ref in refs:
        if int(ref['FormID'], 16) in far:
            continue
        if int(ref['RecordFlags']) & DISTANT:
            distant[ref['ParentWRLD']].append(place(ref)[0])
        if ref['NAME'] in bases:
            same[ref['ParentWRLD'], ref['NAME']].append(place(ref)[0])
    return distant, same, far


@functools.cache
def backdrops(export_dir) -> frozenset:
    """FNV FormIDs of the imposters of each region whose list copies nothing: in none of their mesh boxes stands a
    Visible When Distant reference or another of the same base. One without a mesh counts as a copy.
    See: docs/fork/fo4_pipeline.md#far-imposters
    """
    listed = imposters()
    distant, same, far = _real(export_dir, listed)
    models = {r['FormID']: r.get('Model.MODL', '') for sig in BASES for r in export_records(export_dir, sig)}
    copying = set()
    for fid, ref in far.items():
        box = mesh_box(export_dir, models.get(ref.base, ''))
        there = np.array(distant[ref.world] + same[ref.world, ref.base]).reshape(-1, 3)
        if box is None or ref.holds(box, there):
            copying |= listed[fid]
    return frozenset(fid for fid in far if not listed[fid] & copying)


@functools.cache
def scripted(export_dir) -> frozenset:
    """FNV FormIDs of the imposter references a script names."""
    listed, words = imposters(), script_words(export_dir)
    return frozenset(int(r['FormID'], 16) for r in export_records(export_dir, 'REFR')
                     if r.get('EditorID', '').lower() in words and int(r['FormID'], 16) in listed)
