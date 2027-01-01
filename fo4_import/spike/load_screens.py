"""FNV's loading screens (LSCR) as Fallout 4's.

FNV stretches a screen's picture (ICON) over the whole window; FO4's loading
menu shows a static (NNAM) through a camera of its own. Each picture becomes a
static of one unlit sheet filling that camera's view. FNV shows the screens
bound to the place entered (LNAM) before the unbound ones: each such place has
a location of its own with KEYWORD (builder.place_keywords), a bound screen
tests for its places' locations, and an unbound one for no KEYWORD, not the
Commonwealth and no script hiding them (HIDDEN); STAND_BY shows while one does.

See: docs/fork/fo4_pipeline.md#loading-screens
"""

from pathlib import Path

import numpy as np

from fo4_import.base.source_fault import needed, without_fault
from fo4_import.base.writer import pack_fo4_record
from fo4_import.helpers_plugin import helper_forms
from fo4_import.nif.convert_static import ShapeMaterial, fo4_texture, texture_source
from fo4_import.nif.sheet import sheet
from fo4_import.pipeline.export_index import export_file, export_records, own_records
from fo4_import.spike import conditions as C
from fo4_import.spike.locations import FAMILY_SITE, SITE
from fo4_import.spike.records import pack_ctda, pack_kywd, pack_stat, pack_u32
from fo4_import.spike.statics import write_converted
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: derive_formid sites of a picture's static (key: its texture path), and of KEYWORD and STAND_BY (key: themselves).
PICTURE_SITE, KEYWORD_SITE, STAND_BY_SITE = 'FNV LSCR picture', 'FNV KYWD loading screens', 'FNV LSCR stand by'
#: The keyword of a location that has loading screens of its own.
KEYWORD = 'FNV_OwnLoadScreens'
#: The helper global SetLocationSpecificLoadScreensOnly sets, and the screen of FO3's fallback picture (no text).
HIDDEN, STAND_BY = 'TES4OwnLoadScreensOnly', 'LoadScreenStandBy'
STAND_BY_PICTURE = 'Interface\\Loading\\loading_screen01.dds'
#: Fallout4.esm CommonwealthLocation, the root of its map's locations.
COMMONWEALTH = 0x2CF0
#: LSCR record flags: No Rotation, and Displays In Main Menu (the same in both games).
NO_ROTATION, MAIN_MENU = 0x8000, 0x400
#: The loading menu camera's view just before its own backdrop (y 1475): distance, half width and half height.
AWAY, HALF_WIDTH, HALF_HEIGHT = 1470.0, 555.6, 312.7


def picture_sheet(source: str):
    """The mesh showing FNV texture `source` over the whole loading screen (module notes)."""
    corners = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)], float)
    points = np.column_stack([corners[:, 0] * HALF_WIDTH, np.full(4, AWAY), corners[:, 1] * HALF_HEIGHT])
    look = {'texture': fo4_texture(source), 'vertex_alpha': False, 'two_sided': False, 'falloff': None,
            'external': False, 'alpha': 1.0}
    return sheet('LoadScreen', (points, (corners * (1, -1) + 1) / 2, np.tile((0.0, -1.0, 0.0), (4, 1))),
                 np.array([(0, 1, 2), (0, 2, 3)]), ShapeMaterial('unlit', '', look, [source], None, None))


def bound_places(rec: dict, grid: dict) -> list:
    """The FNV cells and worldspaces loading screen `rec` is bound to, 0 for a grid cell there is none of (`grid`:
    {(worldspace, x, y): FNV cell}); empty for an unbound screen."""
    out = []
    for i in range(int(rec.get('LocationCount', 0) or 0)):
        direct, world = (int(rec[f'Location[{i}].{key}'], 16) for key in ('Direct', 'Indirect'))
        at = (world, int(rec[f'Location[{i}].GridX']), int(rec[f'Location[{i}].GridY']))
        out.append(direct or grid.get(at, 0))
    return out


class LoadScreens:
    """The loading screens of one build: their places marked in builder.place_keywords, then the records."""

    def __init__(self, builder, export_dir: Path):
        """Mark the places the screens of `export_dir` and its masters are bound to; write KEYWORD."""
        self.builder, self.export_dir, self.statics, self.hidden = builder, export_dir, {}, 0
        grid = {(int(r['ParentWRLD'], 16), int(r['XCLC.X']), int(r['XCLC.Y'])): int(r['FormID'], 16)
                for r in export_records(export_dir, 'CELL') if 'ParentWRLD' in r and 'XCLC.X' in r}
        self.places = {r['FormID']: bound_places(r, grid) for r in export_records(export_dir, 'LSCR')}
        self.keyword = builder.writer.derive_formid(KEYWORD_SITE, KEYWORD)
        builder.writer.add_record('KYWD', pack_kywd(self.keyword, KEYWORD, 0))
        for place in sorted({p for places in self.places.values() for p in places} - {0}):
            builder.place_keywords.setdefault(place, []).append(self.keyword)

    def write(self, data_dir: Path, helper: int) -> None:
        """Write the plugin's own screens and overrides, each on its FNV id, and STAND_BY in the masterless build;
        `helper`: the helper plugin's index."""
        self.hidden, writer = helper_forms(helper)['GlobalVariable'][HIDDEN], self.builder.writer
        for rec in own_records(self.export_dir, 'LSCR'):
            tests = self._tests(rec)
            if tests:
                self._add(self.builder.fnv_id(rec['FormID']), rec, tests, data_dir)
            else:
                self.builder.counts['loading screen left out (bound to no built place)'] += 1
        if writer.from_master(STAND_BY_SITE, STAND_BY) is None:
            self._add(writer.derive_formid(STAND_BY_SITE, STAND_BY), {'EditorID': STAND_BY, 'ICON': STAND_BY_PICTURE},
                      self._anywhere(1.0), data_dir)

    def _add(self, fid: int, rec: dict, tests: bytes, data_dir: Path) -> None:
        """Write screen `rec` as `fid` with conditions `tests`."""
        body = pack_string_subrecord('EDID', f'FNV_{rec["EditorID"]}') + pack_string_subrecord('DESC', rec.get('DESC', ''))
        body += tests + pack_u32('NNAM', self._picture(rec.get('ICON', ''), data_dir))
        body += pack_subrecord('ONAM', bytes(4)) + pack_subrecord('ZNAM', bytes(8))
        flags = NO_ROTATION | int(rec.get('RecordFlags', 0)) & MAIN_MENU
        self.builder.writer.add_record('LSCR', pack_fo4_record('LSCR', fid, flags, body))
        self.builder.counts['LSCR'] += 1

    def _anywhere(self, hidden: float) -> bytes:
        """Conditions: FNV's places without own screens, with HIDDEN at `hidden`."""
        return b''.join(pack_ctda(0, value, C.FO4.index(name), form) for name, form, value in (
            ('GetInCurrentLocation', COMMONWEALTH, 0.0), ('LocationHasKeyword', self.keyword, 0.0),
            ('GetGlobalValue', self.hidden, hidden)))

    def _tests(self, rec: dict) -> bytes:
        """Screen `rec`'s conditions; b'' for one bound only to places no build has."""
        places = self.places[rec['FormID']]
        found = sorted(set(filter(None, map(self._location, places))))
        here = C.FO4.index('GetInCurrentLocation')
        return b''.join(pack_ctda(C.OR_NEXT if fid != found[-1] else 0, 1.0, here, fid)
                        for fid in found) if places else self._anywhere(0.0)

    def _location(self, place: int) -> 'int | None':
        """FNV cell or worldspace `place`'s FO4 location, this build's or a built master's; None when neither has one."""
        writer, key = self.builder.writer, f'{place:08X}'
        site = SITE if self.builder.fnv_types.get(place) == 'WRLD' else FAMILY_SITE
        if key in self.builder.places:
            return self.builder.places[key]
        return writer.derive_formid(site, place) if place in self.builder.cell_ids else writer.from_master(site, place)

    def _picture(self, icon: str, data_dir: Path) -> int:
        """The static showing FNV picture `icon`, made once; 0 for none or one no export layer holds."""
        source = texture_source(icon)
        if source not in self.statics:
            path = export_file(self.export_dir, source.replace('\\', '/'))
            there = bool(icon) and without_fault(needed, path, 'texture') is not None
            self.statics[source] = self._static(source, data_dir) if there else 0
        return self.statics[source]

    def _static(self, source: str, data_dir: Path) -> int:
        """Write the static and files of picture `source`; its FormID."""
        rel = source[len('textures\\'):-len('.dds')]
        model, bounds = write_converted(self.export_dir, picture_sheet(source), f'{rel}.nif', data_dir)
        fid = self.builder.writer.derive_formid(PICTURE_SITE, source)
        edid = f'FNV_LoadScreen_{rel.rsplit(chr(92), 1)[-1]}'.replace(' ', '')
        self.builder.writer.add_record('STAT', pack_stat(fid, edid, model, bounds))
        self.builder.counts['STAT (loading screen picture)'] += 1
        return fid
