"""Fallout 4 locations for FNV's places, and FNV's encounter zones.

FNV has no location records. Its authored places are the regions with a map
name (RDMP: the name FNV shows for where the player stands), drawn as
polygons over a worldspace (RPLD points). Each becomes a location under a
root location for the worldspace, its map marker the built marker of the
same name; an exterior cell takes the region whose polygon holds its centre
(else the root), and an interior the location of the exterior door that
leads into it, passed on through interiors. Encounter zones convert one to
one (owner, rank, minimum level, flags: FO4 adds a location and a maximum).

See: docs/fork/fo4_pipeline.md#locations
"""

import collections
import struct

from fo4_import.base.install import source_walk
from fo4_import.base.master_overrides import master_records
from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.interiors import by_cell
from fo4_import.spike.records import pack_keywords
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: derive_formid site of the generated locations (key: the FNV region's or worldspace's FormID).
SITE = 'FNV LCTN'
#: derive_formid site of a cell's own location (own_location; key: the FNV cell's FormID).
FAMILY_SITE = 'FNV LCTN cell family'
#: Units per exterior grid cell.
CELL_UNITS = 4096.0
#: LCTN ANAM (actor fade multiplier), vanilla's on every location.
FADE = struct.pack('<f', 1.0)


def inside(polygon: list, x: float, y: float) -> bool:
    """Whether point (x, y) lies in `polygon` [(x, y)] (even-odd rule)."""
    hit = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def through_doors(all_refs: list, starts: list, interiors: list, known: dict) -> dict:
    """`known` {FNV interior FormID (hex): location} with each of `interiors` a door of `starts` [(door, location)]
    leads into, passed on through interior doors; nearest door first."""
    doors = {r['FormID']: r for r in all_refs if 'XTEL.Door' in r}
    cell_doors, wanted, out = by_cell(doors.values()), {c['FormID'] for c in interiors}, dict(known)
    todo = collections.deque(starts)
    while todo:
        door, location = todo.popleft()
        cell = doors.get(door['XTEL.Door'], {}).get('ParentCELL')
        if cell in wanted and cell not in out:
            out[cell] = location
            todo.extend((d, location) for d in cell_doors[cell])
    return out


def with_masters(builder, all_refs: list, interiors: list, places: dict) -> dict:
    """`places` (Locations.interiors) where each of `interiors` a built master holds keeps the master's location, and
    a room reached only through one takes it.
    See: docs/fork/fo4_pipeline.md#master-locations
    """
    ours = {builder.fnv_id(cell['FormID']): cell['FormID'] for cell in interiors}
    wanted = {fid: b'CELL' for fid in ours if fid in (builder.in_masters or ())}
    found = master_records(builder.built, wanted, builder.masters) if wanted else {}
    located = {ours[fid]: dict(subrecords(body)).get(b'XLCN') for fid, (_, body) in found.items()}
    held = {cell: struct.unpack('<I', xlcn)[0] for cell, xlcn in located.items() if xlcn}
    starts = [(ref, held[ref['ParentCELL']]) for ref in all_refs if 'XTEL.Door' in ref and ref.get('ParentCELL') in held]
    return {**through_doors(all_refs, starts, interiors, held), **places, **held}


def own_location(builder, cell: dict, parent: int, shown: dict) -> int:
    """FNV `cell`'s own location, written: a child of `parent` (0 for none) with its name and marker (`shown`
    {location: (name, marker)}) and the keywords of builder.place_keywords.
    See: docs/fork/fo4_pipeline.md#cell-families
    """
    fnv = int(cell['FormID'], 16)
    fid, edid = builder.writer.derive_formid(FAMILY_SITE, fnv), cell.get('EditorID') or cell['FormID']
    name, marker = shown.get(parent, (cell.get('FULL') or edid, 0))
    builder.writer.add_record('LCTN', pack_lctn(fid, f'FNV_{edid}CellLocation', name, parent, marker,
                                                tuple(sorted(builder.place_keywords[fnv]))))
    builder.counts['LCTN (one cell)'] += 1
    return fid


def own_interiors(builder, interiors: list, shown: dict) -> None:
    """Give each of `interiors` in builder.place_keywords its own_location in `builder.places`; a cell a built master
    holds keeps that one's.
    See: docs/fork/fo4_pipeline.md#loading-screens
    """
    for cell in interiors:
        fid = cell['FormID']
        if int(fid, 16) in builder.place_keywords and builder.fnv_id(fid) not in (builder.in_masters or ()):
            builder.places[fid] = own_location(builder, cell, builder.places.get(fid, 0), shown)


def map_regions(world: int) -> list:
    """[(FormID, EditorID, map name, [polygon])] of FalloutNV.esm's regions in `world` that have a map name."""
    out = []
    for rec, _ in source_walk(b'REGN'):
        subs = list(subrecords(rec.body))
        found = dict(subs)
        if b'RDMP' not in found or struct.unpack('<I', found.get(b'WNAM', bytes(4)))[0] != world:
            continue
        polygons = [list(struct.iter_unpack('<2f', d)) for t, d in subs if t == b'RPLD']
        out.append((rec.form_id, found[b'EDID'].rstrip(b'\0').decode('cp1252'),
                    found[b'RDMP'].rstrip(b'\0').decode('cp1252'), polygons))
    return out


def pack_lctn(fid: int, edid: str, name: str, parent: int, marker: int, keywords: tuple = ()) -> bytes:
    """A location: name, `keywords`, parent location and map marker (0 for none), radius 0, actor fade 1."""
    subs = pack_subrecord('EDID', f'{edid}\0'.encode('cp1252')) + pack_subrecord('FULL', f'{name}\0'.encode('cp1252'))
    subs += pack_keywords(keywords) + (pack_subrecord('PNAM', struct.pack('<I', parent)) if parent else b'')
    subs += pack_subrecord('MNAM', struct.pack('<I', marker)) if marker else b''
    return pack_fo4_record('LCTN', fid, 0, subs + pack_subrecord('RNAM', bytes(4)) + pack_subrecord('ANAM', FADE))


class Locations:
    """A worldspace's root location and its map regions' locations (`by_region`: FNV region -> location), written
    once; at() finds a point's."""

    def __init__(self, builder, world: dict, markers: dict):
        """Write the locations of FNV worldspace `world` (its export record); `markers` {map name: FO4 marker}."""
        fnv, self.builder = int(world['FormID'], 16), builder
        self.root = builder.writer.derive_formid(SITE, fnv)
        self.shown = {self.root: (world.get('FULL', world['EditorID']), 0)}
        keywords = tuple(builder.place_keywords.get(fnv, ()))
        builder.writer.add_record('LCTN', pack_lctn(self.root, f'FNV_{world["EditorID"]}Location',
                                                    *self.shown[self.root], 0, keywords))
        self.regions, self.by_region = [], {}
        for region, edid, name, polygons in map_regions(fnv):
            fid = builder.writer.derive_formid(SITE, region)
            self.shown[fid] = (name, markers.get(name, 0))
            builder.writer.add_record('LCTN', pack_lctn(fid, f'FNV_{edid}Location', name, self.root, self.shown[fid][1],
                                                        keywords))
            self.regions.append((fid, polygons))
            self.by_region[region] = fid
        builder.counts['LCTN'] += 1 + len(self.regions)

    def of_cell(self, cell: dict, grid: tuple) -> int:
        """The location of FNV exterior cell `cell` at `grid`: of_grid's, or for one in builder.place_keywords its
        own_location under that."""
        parent = self.of_grid(grid)
        if int(cell['FormID'], 16) not in self.builder.place_keywords:
            return parent
        return own_location(self.builder, cell, parent, self.shown)

    def at(self, x: float, y: float) -> int:
        """The first region (by FormID) holding point (x, y), else the root."""
        return next((fid for fid, polygons in self.regions if any(inside(p, x, y) for p in polygons)), self.root)

    def of_grid(self, grid: tuple) -> int:
        """The location of grid cell `grid` (x, y), by its centre."""
        return self.at((grid[0] + 0.5) * CELL_UNITS, (grid[1] + 0.5) * CELL_UNITS)

    def interiors(self, all_refs: list, outside: list, interiors: list) -> dict:
        """{interior FormID: location}, through_doors from the doors of `outside`."""
        starts = [(d, self.at(float(d['PosX']), float(d['PosY'])))
                  for d in sorted(outside, key=lambda r: r['FormID']) if 'XTEL.Door' in d]
        return through_doors(all_refs, starts, interiors, {})


def zone_ids(builder, export_dir) -> dict:
    """{FNV FormID: FO4} of every FNV encounter zone, before they are written."""
    return {int(rec['FormID'], 16): builder.fnv_id(rec['FormID']) for rec in export_records(export_dir, 'ECZN')}


def encounter_zones(builder, export_dir, owners: dict) -> None:
    """Write every FNV encounter zone on its zone_ids FormID; an owner maps through `owners`."""
    for rec in export_records(export_dir, 'ECZN'):
        fid = builder.zones[int(rec['FormID'], 16)]
        owner = owners.get(int(rec.get('DATA.Owner', '0'), 16), 0)
        data = struct.pack('<IIbbBb', owner, 0, int(rec.get('DATA.Rank', 0)), int(rec.get('DATA.MinLevel', 0)),
                           int(rec.get('DATA.Flags', 0)), 0)
        body = pack_subrecord('EDID', f'FNV_{rec["EditorID"]}\0'.encode('cp1252')) + pack_subrecord('DATA', data)
        builder.writer.add_record('ECZN', pack_fo4_record('ECZN', fid, 0, body))
        builder.counts['ECZN'] += 1
