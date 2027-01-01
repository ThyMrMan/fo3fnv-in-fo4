"""FNV placeable water (PWAT) as Fallout 4's: Fallout4.esm's own water tiles, typed by FNV's water. Cells and
worldspaces name the same water types (of, interior, world).

FO4 places water as an activator with a water type (ACTI WNAM) on a generic
tile its reference scales: Water\\Water1024.nif (a 1024-unit square with
BSWaterShaderProperty and a convex volume on collision layer 11, water) or
WaterCircle1024.nif, 37 of Fallout4.esm's 45. A PWAT becomes such an
activator, and its reference becomes tiles (scol parts) covering its mesh:
squares of the shorter side in a row along the longer one; a mesh filling
under 90% of its extent is round and takes the circle. Its water type is a
copy of the Fallout4.esm placeable water type nearest in shallow and deep
color, its colors and fog (water_look) and its drinking (XNAM) and contact
(YNAM) spells FNV's own (water_spells). FNV's WATR visual data (DNAM) and
drinking spell (XNAM) are read from FalloutNV.esm.

See: docs/fork/fo4_pipeline.md#placeable-water
"""

import math
import struct
from pathlib import Path

import numpy as np
from pyffi.formats.nif import NifFormat

from fo4_import.base.install import source_walk
from fo4_import.base.source_fault import needed, without_fault
from fo4_import.base.strings import as_text
from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import asset_root
from fo4_import.spike.water_look import with_own_look
from fo4_import.spike.water_spells import water_spells_of
from fo4_import.spike.weather_imagespace import world_form
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: Fallout4.esm's placeable water tiles, their side in game units.
SQUARE, ROUND, TILE = 'Water\\Water1024.nif', 'Water\\WaterCircle1024.nif', 1024.0
#: A mesh filling less of its extent than this is round (a circle fills pi / 4).
ROUND_FILL = 0.9
#: Byte offsets of the shallow and deep colors in a WATR's DNAM: FNV's, FO4's.
FNV_COLORS, FO4_COLORS = 40, 4
#: The engine's default water in all three games: FNV's and FO3's DefaultWater, FO4's ExtOceanWater.
DEFAULT_TYPE = 0x18
#: ledger sites of a water type copy, a pool's or interior's and an outdoor cell's or worldspace's (key: the FNV WATR).
WATER_SITE, OPEN_SITE = 'FNV placeable water type', 'FNV cell water type'
#: CELL DATA flag of an interior.
INTERIOR = 0x1


def _colors(dnam: bytes, at: int) -> np.ndarray:
    """The shallow and deep RGB colors at `at` in a WATR DNAM."""
    return np.array(list(dnam[at:at + 3]) + list(dnam[at + 4:at + 7]), dtype=float)


def mesh_shape(path: Path) -> tuple:
    """((x, y) centre, (width, length) along x and y, round) of the FNV water mesh at `path`, from its triangles."""
    data = NifFormat.Data()
    with open(path, 'rb') as f:
        data.read(f)
    points, area = [], 0.0
    for block in data.blocks:
        if isinstance(block, (NifFormat.NiTriStripsData, NifFormat.NiTriShapeData)):
            verts = np.array([(v.x, v.y) for v in block.vertices])
            points.append(verts)
            for a, b, c in block.get_triangles():
                (x1, y1), (x2, y2) = verts[b] - verts[a], verts[c] - verts[a]
                area += abs(x1 * y2 - x2 * y1) / 2
    every = np.concatenate(points)
    low, high = every.min(axis=0), every.max(axis=0)
    size = high - low
    return tuple((low + high) / 2), tuple(size), area < ROUND_FILL * size[0] * size[1]


def tiles(center: tuple, size: tuple, round_: bool) -> list:
    """[(x, y, z, rx, ry, rz, scale)] of the TILE-sided tiles covering a mesh: one for a round one, else squares
    of the shorter side spaced evenly along the longer."""
    short, long_ = sorted(size)
    count = 1 if round_ else max(1, math.ceil(long_ / short - 1e-6))
    step = (long_ - short) / (count - 1) if count > 1 else 0.0
    along = 1 if size[1] >= size[0] else 0
    out = []
    for i in range(count):
        at = list(center)
        at[along] += -(long_ - short) / 2 + i * step
        out.append((at[0], at[1], 0.0, 0.0, 0.0, 0.0, short / TILE))
    return out


class PlaceableWater:
    """FO4 water activators and tiles for FNV PWATs, written through a cell builder."""

    def __init__(self, builder, export_dir: Path):
        """Index FNV's waters and Fallout4.esm's placeable water types, tile activators and spells."""
        self.builder, self.meshes = builder, asset_root(export_dir, 'meshes')
        self.fnv = {r.form_id: dict(subrecords(r.body)) for r, _ in source_walk(b'WATR')}
        actis = [r for r, _ in walk(builder.fo4, b'ACTI') if first_sub(r.body, b'WNAM')]
        placed = {struct.unpack('<I', first_sub(r.body, b'WNAM'))[0] for r in actis}
        waters = {r.form_id: r.body for r, _ in walk(builder.fo4, b'WATR') if first_sub(r.body, b'XNAM')}
        self.fo4 = {f: body for f, body in waters.items() if f in placed}
        outdoors = outdoor_types(builder.fo4)
        self.open = {f: body for f, body in waters.items() if f in outdoors}
        self.templates = {(first_sub(r.body, b'MODL') or b'').rstrip(b'\0').decode(): r.body for r in actis}
        self.types, self.shapes = {}, {}

    def shape(self, rec: dict) -> tuple:
        """mesh_shape() of FNV PWAT `rec`'s mesh, read once; SourceFault for one no export layer holds."""
        model = rec['Model.MODL'].replace('\\', '/').lower()
        if model not in self.shapes:
            self.shapes[model] = mesh_shape(needed(self.meshes / model))
        return self.shapes[model]

    def parts(self, fnv_fid: int, rec: dict) -> list:
        """`rec`'s tiles as scol parts [(its FormID, placement)]; [] without its mesh."""
        shape = without_fault(self.shape, rec)
        return [(fnv_fid, tile) for tile in tiles(*shape)] if shape else []

    def record(self, fid: int, rec: dict) -> int:
        """Write FNV PWAT `rec` as an ACTI on `fid`: the round or square tile's vanilla activator, FNV's EditorID
        and its water type (water_type); `fid`."""
        mesh = ROUND if self.shape(rec)[2] else SQUARE
        subs = []
        for tag, data in subrecords(self.templates[mesh]):
            if tag == b'EDID':
                data = f'FNV_{rec["EditorID"]}'.encode('cp1252') + b'\0'
            elif tag == b'WNAM':
                data = struct.pack('<I', self.water_type(int(rec['DNAM.Water'], 16)))
            subs.append(pack_subrecord(tag.decode(), data))
        self.builder.writer.add_record('ACTI', pack_fo4_record('ACTI', fid, 0, b''.join(subs)))
        self.builder.counts['placeable water'] += 1
        return fid

    def of(self, fnv_water: int, outdoors: bool = True) -> int:
        """water_type() of FNV WATR `fnv_water`; 0 for one no source holds."""
        return self.water_type(fnv_water, outdoors) if fnv_water in self.fnv else 0

    def interior(self, cell: dict) -> int:
        """Flooded FNV interior `cell`'s water type, else FNV's default."""
        return self.of(int(cell.get('XCWT.Water', '0'), 16) or DEFAULT_TYPE, False)

    def world(self, world: dict) -> dict:
        """{NAM2, NAM3}: the near and distant water types of FNV worldspace `world`, each where FNV has it.
        See: docs/fork/fo4_pipeline.md#cell-water
        """
        far = world_form(int(world['FormID'], 16), b'NAM3')
        made = {b'NAM2': self.of(int(world.get('NAM2.Water', '0'), 16)), b'NAM3': self.of(far)}
        return {tag: struct.pack('<I', fid) for tag, fid in made.items() if fid}

    def water_type(self, fnv_water: int, outdoors: bool = False) -> int:
        """The FO4 WATR made once for FNV WATR `fnv_water`: a vanilla type (_template), FNV's colors, fog, spells."""
        if (fnv_water, outdoors) in self.types:
            return self.types[fnv_water, outdoors]
        fnv = self.fnv[fnv_water]
        body = self._template(fnv_water, self.open if outdoors else self.fo4)
        spell = struct.unpack('<I', fnv[b'XNAM'])[0] if b'XNAM' in fnv else 0
        made = water_spells_of(self.builder)
        spells = (made.drink(spell), made.contact(spell))
        fid = self.builder.writer.derive_formid(OPEN_SITE if outdoors else WATER_SITE, f'{fnv_water:08X}')
        edid = 'FNV_' + fnv[b'EDID'].rstrip(b'\0').decode('cp1252') + ('Open' if outdoors else '')
        body = retyped(body, edid, spells, visual_data(fnv))
        self.builder.writer.add_record('WATR', pack_fo4_record('WATR', fid, 0, body))
        self.types[fnv_water, outdoors] = fid
        return fid

    def _template(self, fnv_water: int, vanilla: dict) -> bytes:
        """The body of FNV WATR `fnv_water`'s nearest-colored type of `vanilla`; DefaultWater takes FO4's, its form.
        See: docs/fork/fo4_pipeline.md#cell-water
        """
        if fnv_water == DEFAULT_TYPE and DEFAULT_TYPE in vanilla:
            return vanilla[DEFAULT_TYPE]
        colors = _colors(visual_data(self.fnv[fnv_water]), FNV_COLORS)
        return min(vanilla.values(), key=lambda w: np.abs(_colors(first_sub(w, b'DNAM'), FO4_COLORS) - colors).sum())


def outdoor_types(fo4: bytes) -> set:
    """The water types `fo4`'s exterior cells (XCWT) and worldspaces (NAM2) name."""
    cells = (dict(subrecords(r.body)) for r, _ in walk(fo4, b'CELL'))
    named = [c[b'XCWT'] for c in cells if b'XCWT' in c and not c.get(b'DATA', b'\0')[0] & INTERIOR]
    named += [first_sub(r.body, b'NAM2') or bytes(4) for r, _ in walk(fo4, b'WRLD')]
    return {struct.unpack('<I', form)[0] for form in named}


def visual_data(water: dict) -> bytes:
    """FNV WATR `water`'s visual data: DNAM, else its older form, DATA.
    See: docs/fork/fo4_pipeline.md#water-visual-data
    """
    return water.get(b'DNAM') or water[b'DATA']


def retyped(body: bytes, edid: str, spells: tuple, visual: bytes) -> bytes:
    """WATR `body`'s subrecords as `edid`, its drinking spell (XNAM) and contact spell (YNAM; 0: none) `spells`, the
    colors and fog of FNV visual data `visual`."""
    own = {b'EDID': pack_string_subrecord('EDID', edid),
           b'DNAM': pack_subrecord('DNAM', with_own_look(first_sub(body, b'DNAM'), visual)),
           b'XNAM': pack_subrecord('XNAM', struct.pack('<I', spells[0])), b'YNAM': b''}
    if spells[1]:
        own[b'XNAM'] += pack_subrecord('YNAM', struct.pack('<I', spells[1]))
    return b''.join(own[tag] if tag in own else pack_subrecord(tag.decode(), as_text(tag, data))
                    for tag, data in subrecords(body))
