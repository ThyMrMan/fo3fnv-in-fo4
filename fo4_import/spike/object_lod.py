"""A build's distant object LOD: each flagged static's LOD meshes (STAT flag and MNAM), and per worldspace the
LODGenx64 rows of the references placed on them, written as the input list pipeline.object_lod bakes.

A static keeps FNV's Visible When Distant flag. Its LOD mesh is FNV's
`<model>_lod.nif`, else, for one at least LOD8_MIN_SIZE across, lod_far_gen's
reduction of its model; either goes through the static mesh path. MNAM
names it at levels 4 and 8, and 16 from LOD16_MIN_SIZE across. A row is
xEdit's FO4 reference line: the REFR as written (degrees), then the base.

Trees: FNV ships no tree LOD lists, so its Has Tree LOD statics popped in.
One keeps its `_lod.nif` when FNV ships one (Joshua tree A), else gets a
crossed card from Fallout 3's tree LOD atlas (TREE_CARDS); a TREE gets a
card of its SpeedTree billboard. Either takes the LOD mesh path above.

See: docs/fork/fo4_pipeline.md#object-lod
See: docs/fork/fo4_pipeline.md#tree-lod
"""

import hashlib
import io
import math
import struct
import tempfile
from pathlib import Path

import numpy as np

from asset_convert.lod.lod_far_gen import generate_far_nif
from asset_convert.lod.lod_gen import LOD8_MIN_SIZE, LOD16_MIN_SIZE
from asset_convert.nif.pyffi_monkey_patch import apply_patches
from fo4_import.base.ba2_pack import stage_texture
from fo4_import.base.master_overrides import of_type
from fo4_import.base.source_fault import without_fault
from fo4_import.base.whole_files import replace_with
from fo4_import.nif.convert_static import fo4_texture
from fo4_import.pipeline.build_inputs import MASTERS
from fo4_import.pipeline.export_index import export_file, source_game
from fo4_import.pipeline.mesh_cache import cached_files
from fo4_import.pipeline.object_lod import list_path
from fo4_import.pipeline.work_cache import cached
from fo4_import.spike import tree_billboard
from fo4_import.spike.records import LOD_PATH
from fo4_import.spike.statics import write_files
from record_convert.base.plugin_reader import subrecords, zstr

apply_patches()
from pyffi.formats.nif import NifFormat
from asset_convert import paths as data_paths

#: STAT flag Has Distant LOD (FNV's Visible When Distant, the same bit), also a reference's.
VISIBLE_DISTANT = 0x8000
#: FNV STAT flag Has Tree LOD (record flag 6, as Fallout 3's).
HAS_TREE_LOD = 0x40
#: Fallout 3 & Anchorage tree LOD cards (Wasteland / dlc02glacier treetypes.lst; see #tree-lod): model -> (rect, size).
TREE_CARDS = {
    'landscape\\trees\\treewastelandevergreen04.nif': ((0.0, 0.5, 0.35692617, 1.0), (338.55756, 526.62073)),
    'landscape\\trees\\treewastelandevergreen03.nif': ((0.61846215, 0.5, 0.79177582, 1.0), (350.64441, 1004.1193)),
    'landscape\\trees\\treewastelandhardwood01.nif': ((0.0, 0.0, 0.5, 0.5), (803.62482, 846.87396)),
    'landscape\\trees\\treedead03.nif': ((0.68818724, 0.0, 0.8039158, 0.5), (160.26001, 753.96527)),
    'landscape\\trees\\treedead04.nif': ((0.8419894, 0.09047115, 0.94584173, 0.49597114), (143.43336, 611.67938)),
    'landscape\\trees\\treedead02.nif': ((0.53505367, 0.15139377, 0.65164417, 0.49989378), (161.20332, 525.79095)),
    'landscape\\trees\\treewastelandevergreen01.nif': ((0.36, 0.49999994, 1.0, 0.7475785), (350.64441, 1004.1193)),
    'landscape\\trees\\treewastelandevergreen02.nif': ((0.0, 0.5, 0.35692617, 1.0), (338.55756, 526.62073)),
    'landscape\\trees\\dlcanchtreewastelandevergreen01.nif': ((0.61846215, 0.5, 0.79177582, 1.0), (350.64441, 1004.1193)),
    'landscape\\trees\\dlcanchtreewastelandhardwood01.nif': ((0.0, 0.0, 0.5, 0.5), (803.62482, 846.87396)),
}
#: The atlas TREE_CARDS map into, under textures (FNV ships Fallout 3's).
TREE_ATLAS = 'landscape\\trees\\treedeadlod.dds'
#: Point Lookout's tree LOD cards (dlc4pointlookout treetypes.lst): model -> (SWAMP_ATLAS rect, card size).
SWAMP_TREE_CARDS = {
    'landscape\\dlc04\\trees\\dlc04swamptree01.nif': ((0.348, 0.507, 0.630, 0.740), (661.1, 1090.3)),
    'landscape\\dlc04\\trees\\dlc04swamptree02.nif': ((0.658, 0.505, 0.811, 0.739), (356.8, 1096.9)),
    'landscape\\dlc04\\trees\\dlc04swamptree03.nif': ((0.021, 0.507, 0.317, 0.740), (694.3, 1091.2)),
    'landscape\\dlc04\\trees\\dlc04tree01.nif': ((0.000, 0.000, 0.500, 0.250), (758.6, 711.5)),
    'landscape\\dlc04\\trees\\dlc04treedead02.nif': ((0.535, 0.076, 0.652, 0.250), (161.2, 525.8)),
    'landscape\\dlc04\\trees\\dlc04treedead03.nif': ((0.688, 0.000, 0.804, 0.250), (160.3, 754.0)),
    'landscape\\dlc04\\trees\\dlc04treedead04.nif': ((0.842, 0.045, 0.946, 0.248), (143.4, 611.7)),
    'landscape\\dlc04\\trees\\dlc04swamptree01canopy.nif': ((0.324, 0.745, 0.634, 0.993), (726.2, 1160.7)),
    'landscape\\dlc04\\trees\\dlc04swamptree02canopy.nif': ((0.637, 0.747, 0.830, 0.988), (451.5, 1124.4)),
    'landscape\\dlc04\\trees\\dlc04swamptree03canopy.nif': ((0.008, 0.755, 0.326, 0.993), (744.7, 1116.3)),
    'landscape\\dlc04\\trees\\dlc04treeh01.nif': ((0.000, 0.000, 0.500, 0.250), (803.6, 846.9)),
    'landscape\\dlc04\\trees\\dlc04treee03.nif': ((0.618, 0.250, 0.792, 0.500), (350.6, 1004.1)),
    'landscape\\dlc04\\trees\\dlc04treee04.nif': ((0.000, 0.250, 0.357, 0.500), (338.6, 526.6)),
}
#: The atlas SWAMP_TREE_CARDS map into, under textures (Point Lookout & FNV both ship it).
SWAMP_ATLAS = 'landscape\\trees\\treeswamplod.dds'
#: A whole billboard texture's UV rectangle.
WHOLE = (0.0, 0.0, 1.0, 1.0)
#: Per source game (export_index.source_game), its own flat tree LOD mesh whose node and properties a card keeps.
CARD_TEMPLATES = {'fnv': Path('meshes') / 'landscape' / 'trees' / 'treejoshanv_lod.nif',
                  'fo3': Path('meshes') / 'landscape' / 'trees' / 'treedead02_lod_flat.nif'}
#: REFR flag Initially Disabled.
INITIALLY_DISABLED = 0x800
#: Bytes of a record's header before its fields (signature, size, flags, FormID, version control, form version).
RECORD_HEADER = 24
#: Where FNV-format reductions of models without a LOD mesh are kept, and their work-cache site.
FAR_CACHE, FAR_SITE = data_paths.FO4_CACHE / 'object_lod' / 'far', 'lod_far_reduction'
#: Empty fields closing a row: enable parent, base and swap materials, a static collection part's 7 transforms.
ROW_TAIL = '\t' * 10


def size(rec: dict) -> int:
    """An FNV record's largest OBND side."""
    return max(abs(int(rec.get(f'OBND.{a}2', 0)) - int(rec.get(f'OBND.{a}1', 0))) for a in 'XYZ')


def model_rel(rec: dict) -> str:
    """An FNV record's model path under meshes, lowercase with backslashes."""
    return rec.get('Model.MODL', '').replace('/', '\\').lower()


def lod_sources(export_dir: Path, recs: list) -> set:
    """FNV `_lod.nif` files of the flagged statics among `recs`."""
    flagged = (r for r in recs if r.get('Signature') == 'STAT' and int(r.get('RecordFlags', 0)) & VISIBLE_DISTANT)
    found = {export_file(export_dir, 'meshes', f'{model_rel(r)[:-4]}_lod.nif') for r in flagged if model_rel(r)}
    return {path for path in found if path.is_file()}


def _reduced(source: Path) -> 'bytes | None':
    """lod_far_gen's reduction of FNV mesh `source`; None if none."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / 'far.nif'
        return target.read_bytes() if generate_far_nif(source, target) else None


def far_source(export_dir: Path, rel: str) -> 'Path | None':
    """The kept reduction (keep) of FNV model `rel`, work-cached by its bytes; None when
    it has no source or cannot be reduced; keyed by the reducer's module, not this one (which reaches the records)."""
    source = export_file(export_dir, 'meshes', rel)
    made = (cached(FAR_SITE, generate_far_nif.__module__, (source.read_bytes(),), lambda: _reduced(source))
            if source.is_file() else None)
    return None if made is None else keep(rel, made)


def keep(rel: str, made: bytes) -> Path:
    """FNV-format LOD mesh `made` of `rel` as a file, `<rel>_lod.nif` in a FAR_CACHE folder of its bytes' own: two
    builds with other meshes at one path never share it.
    See: docs/fork/fo4_build_speed.md#shared-writes
    """
    target = FAR_CACHE / hashlib.sha1(made).hexdigest()[:16] / f'{rel[:-4]}_lod.nif'
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        replace_with(target, made)
    return target


def _card_data(rect: tuple, size: tuple):
    """NiTriShapeData of two crossed quads `size` (width, height) standing on 0, textured by `rect`."""
    (u0, v0, u1, v1), (width, height) = rect, size
    half = width / 2
    corners = [(-half, 0, 0), (half, 0, 0), (half, 0, height), (-half, 0, height),
               (0, -half, 0), (0, half, 0), (0, half, height), (0, -half, height)]
    data = NifFormat.NiTriShapeData()
    data.num_vertices, data.has_vertices, data.has_normals, data.num_uv_sets = 8, True, True, 1
    data.vertices.update_size()
    data.normals.update_size()
    data.uv_sets.update_size()
    for i, (point, normal, uv) in enumerate(zip(corners, [(0, 1, 0)] * 4 + [(1, 0, 0)] * 4,
                                                [(u0, v1), (u1, v1), (u1, v0), (u0, v0)] * 2)):
        data.vertices[i].x, data.vertices[i].y, data.vertices[i].z = point
        data.normals[i].x, data.normals[i].y, data.normals[i].z = normal
        data.uv_sets[0][i].u, data.uv_sets[0][i].v = uv
    data.num_triangles, data.num_triangle_points, data.has_triangles = 4, 12, True
    data.triangles.update_size()
    for t, (a, b, c) in zip(data.triangles, ((0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7))):
        t.v_1, t.v_2, t.v_3 = a, b, c
    points = np.array(corners, float)
    centre = (points.min(axis=0) + points.max(axis=0)) / 2
    data.center.x, data.center.y, data.center.z = centre
    data.radius = float(np.linalg.norm(points - centre, axis=1).max())
    return data


def card_nif(export_dir: Path, texture: str, rect: tuple, size: tuple) -> bytes:
    """An FNV-format crossed-card LOD mesh: the source game's CARD_TEMPLATES node and properties, diffuse `texture`
    (under textures) cut to `rect`, cards `size` (width, height)."""
    data = NifFormat.Data()
    with open(export_file(export_dir, CARD_TEMPLATES[source_game(export_dir)]), 'rb') as f:
        data.read(f)
    strips = next(b for b in data.blocks if isinstance(b, NifFormat.NiTriStrips))
    shape = NifFormat.NiTriShape()
    shape.name, shape.flags, shape.data = b'TreeLodCard', strips.flags, _card_data(rect, size)
    shape.num_properties = strips.num_properties
    shape.properties.update_size()
    for i, prop in enumerate(strips.properties):
        shape.properties[i] = prop
    _card_texture(export_dir, strips.properties, texture)
    data.roots[0].children[0] = shape
    out = io.BytesIO()
    data.write(out)
    return out.getvalue()


def _card_texture(export_dir: Path, props, texture: str) -> None:
    """Put diffuse `texture` on a card's shader: a lit one's texture set (its `_n` beside it or none), an unlit
    one's file and its NiTexturingProperty's base source."""
    path = f'textures\\{texture}'.encode()
    for prop in props:
        if isinstance(prop, NifFormat.BSShaderPPLightingProperty):
            normal = f'{texture[:-4]}_n.dds'
            prop.texture_set.textures[0] = path
            prop.texture_set.textures[1] = (f'textures\\{normal}'.encode()
                                            if export_file(export_dir, 'textures', normal).is_file() else b'')
        elif isinstance(prop, NifFormat.BSShaderNoLightingProperty):
            prop.file_name = path
        elif isinstance(prop, NifFormat.NiTexturingProperty) and prop.has_base_texture:
            prop.base_texture.source.file_name = path


def mnam(lod: str, across: int) -> tuple:
    """MNAM meshes of LOD mesh `lod` on a static `across` units at its widest."""
    return lod, lod, lod if across >= LOD16_MIN_SIZE else '', ''


def _degrees(angles: tuple) -> str:
    """Rotations in radians as LODGen's tab-separated degrees."""
    return '\t'.join(f'{math.degrees(a):.4f}' for a in angles)


class ObjectLod:
    """The LOD meshes of a build's flagged statics, and the LODGen rows of the worldspace being placed."""

    def __init__(self, builder):
        """For `builder`, a CellBuilder; `taken`: the FormIDs of bases a master made."""
        self.builder, self.bases, self.rows, self.world, self.worlds = builder, {}, [], None, []
        self.taken, self.theirs = set(), None

    def _converted(self, rel: str, source: Path) -> 'str | None':
        """FO4 path (under Meshes) of FNV-format LOD mesh `source` made for model `rel`, through the static path;
        None, no LOD mesh, for a source fault (counted)."""
        builder = self.builder
        files = without_fault(cached_files, source, builder.export_dir)
        if files is None:
            builder.counts['LOD meshes left out (a source fault)'] += 1
            return None
        builder.meshes[f'{rel}#lod'] = write_files(builder.export_dir, files, f'{rel[:-4]}_lod.nif', builder.data_dir)
        return builder.meshes[f'{rel}#lod'][0]

    def _shipped(self, rel: str) -> 'str | None':
        """FO4 path of `rel`'s converted `_lod.nif`; None: none shipped, or faulted."""
        lod = f'{rel[:-4]}_lod.nif'
        shipped = export_file(self.builder.export_dir, 'meshes', lod).is_file()
        return (self.builder.mesh(lod)[0] or None) if shipped else None

    def _lod_mesh(self, rec: dict) -> 'str | None':
        """FO4 path (under Meshes) of FNV static `rec`'s converted LOD mesh (module notes); None without one."""
        rel = model_rel(rec)
        shipped = self._shipped(rel)
        far = far_source(self.builder.export_dir, rel) if shipped is None and size(rec) >= LOD8_MIN_SIZE else None
        if far is None:
            return shipped
        self.builder.counts['object LOD meshes reduced from the model'] += 1
        return self._converted(rel, far)

    def _rendered_tree_card(self, rel: str) -> 'tuple | None':
        """(FO4 LOD mesh path, max card side) from an orthographically rendered billboard for tall tree `rel`,
        or None if not a tall tree."""
        if not tree_billboard.is_tree_model(rel):
            return None
        made = tree_billboard.render(self.builder.export_dir, rel)
        if made is None:
            return None
        dds, card_size = made
        stem = Path(rel.replace('\\', '/')).stem.lower()
        texture = f'trees\\billboards\\gen_{stem}.dds'
        cache_path = tree_billboard.BILLBOARD_ROOT / 'textures' / texture.replace('\\', '/')
        if not cache_path.is_file() or cache_path.read_bytes() != dds:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            replace_with(cache_path, dds)
        sig = f'tree_billboard {hashlib.sha1(dds).hexdigest()}'
        stage_texture(self.builder.data_dir, fo4_texture(f'textures\\{texture}'),
                      lambda: (sig, lambda target: target.write_bytes(dds)))
        lod = self._converted(rel, keep(rel, card_nif(self.builder.export_dir, texture, WHOLE, card_size)))
        return (lod, max(card_size)) if lod is not None else None

    def _tree_lod(self, rec: dict) -> tuple:
        """(FO4 LOD mesh path or None, card size) of Has Tree LOD static `rec`: shipped `_lod.nif`, else authored
        TREE_CARDS / SWAMP_TREE_CARDS card, else a rendered billboard for tall uncovered trees."""
        rel = model_rel(rec)
        shipped = self._shipped(rel)
        if shipped is not None:
            return shipped, 0.0
        for atlas, table in ((TREE_ATLAS, TREE_CARDS), (SWAMP_ATLAS, SWAMP_TREE_CARDS)):
            card = table.get(rel)
            if card is not None and (atlas == TREE_ATLAS or export_file(self.builder.export_dir, 'textures',
                                                                        atlas).is_file()):
                lod = self._converted(rel, keep(rel, card_nif(self.builder.export_dir, atlas, *card)))
                return lod, max(card[1])
        rendered = self._rendered_tree_card(rel)
        return rendered if rendered is not None else (None, 0.0)

    def _named(self, fid: int, edid: str, model: str, lod: str, across: float) -> tuple:
        """(record flags, MNAM meshes) of a static on `fid` with LOD mesh `lod`, `across` units at its widest;
        noted for rows."""
        lods = mnam(lod, across)
        self._note(fid, edid, model, lods)
        return VISIBLE_DISTANT, lods

    def _note(self, fid: int, edid: str, model: str, lods: tuple) -> None:
        """Keep static `fid`'s part of a row: name, flags, `model` and `lods`."""
        named = '\t'.join(f'meshes\\{m}'.lower() if m else '' for m in (model, *lods))
        self.bases[fid] = f'{edid}\t{VISIBLE_DISTANT:08X}\t\t{named}'

    def _base(self, fid: int) -> 'str | None':
        """Base `fid`'s part of a row; one a master made (taken) read from its record, once. None without LOD meshes."""
        if fid in self.taken:
            self.taken.discard(fid)
            if self.theirs is None:
                self.theirs = of_type(self.builder.built, b'STAT', self.builder.masters)
            _, body = self.theirs.get(fid, (0, None))
            MASTERS.record(fid, b'STAT', body)
            subs = dict(subrecords(body or b''))
            if b'MNAM' in subs:
                lods = tuple(zstr(subs[b'MNAM'][at:at + LOD_PATH]) for at in range(0, len(subs[b'MNAM']), LOD_PATH))
                self._note(fid, zstr(subs[b'EDID']), zstr(subs[b'MODL']), lods)
        return self.bases.get(fid)

    def stat(self, fid: int, rec: dict, edid: str, model: str) -> tuple:
        """(record flags, MNAM meshes) of FNV static `rec` written on `fid` as `edid` with `model`; noted for rows.
        A Has Tree LOD static gets _tree_lod's, flagged only with one."""
        flags, across = int(rec.get('RecordFlags', 0)), float(size(rec))
        if flags & VISIBLE_DISTANT:
            lod = self._lod_mesh(rec)
            self.builder.counts['flagged statics with an LOD mesh' if lod else 'flagged statics without one'] += 1
        else:
            lod, card_span = self._tree_lod(rec) if flags & HAS_TREE_LOD else (None, 0.0)
            if lod is None:
                return 0, ()
            across = max(across, card_span)
            self.builder.counts['tree LOD statics with an LOD mesh'] += 1
        return (VISIBLE_DISTANT, ()) if lod is None else self._named(fid, edid, model, lod, across)

    def tree(self, fid: int, rec: dict, edid: str, model: str) -> tuple:
        """(record flags, MNAM meshes) of FNV TREE `rec` written as a static on `fid`: a card of its SpeedTree
        billboard (textures\\trees\\billboards\\<.spt name>.dds) at its billboard size; (0, ()) without one."""
        stem = Path(rec['Model.MODL'].replace('\\', '/')).stem.lower()
        texture = f'trees\\billboards\\{stem}.dds'
        if not export_file(self.builder.export_dir, 'textures', texture).is_file():
            return 0, ()
        card = (float(rec['BNAM.BillboardWidth']), float(rec['BNAM.BillboardHeight']))
        rel = f'trees\\{stem}.nif'
        lod = self._converted(rel, keep(rel, card_nif(self.builder.export_dir, texture, WHOLE, card)))
        if lod is None:
            return 0, ()
        self.builder.counts['TREE with a billboard LOD card'] += 1
        return self._named(fid, edid, model, lod, max(card))

    def begin(self, world: str) -> None:
        """Collect rows for FO4 worldspace `world`."""
        self.world, self.rows = world, []

    def add(self, record: bytes, fnv_flags: int) -> None:
        """Row of placed REFR `record`, read back as written, while a worldspace is being placed and its base has
        LOD meshes; one starting disabled only when it has an XESP enable parent or FNV flags (`fnv_flags`) it
        Visible When Distant. A disabled or non-LOD override of a master reference emits a '-<FID>' tombstone."""
        if self.world is None:
            return
        flags, fid = struct.unpack_from('<2I', record, 8)
        fields = dict(subrecords(record[RECORD_HEADER:]))
        entry = self._base(struct.unpack('<I', fields.get(b'NAME', bytes(4)))[0])
        if entry is None or flags & INITIALLY_DISABLED and b'XESP' not in fields and not fnv_flags & VISIBLE_DISTANT:
            masters = getattr(getattr(self.builder, 'writer', None), 'masters', ())
            if (fid >> 24) < len(masters):
                self.rows.append(f'-{fid:08X}')
            return
        x, y, z, *rotation = struct.unpack('<6f', fields[b'DATA'])
        scale = struct.unpack('<f', fields[b'XSCL'])[0] if b'XSCL' in fields else 1.0
        self.rows.append(f'{fid:08X}\t{flags:08X}\t{x:.4f}\t{y:.4f}\t{z:.4f}\t{_degrees(rotation)}\t{scale:.4f}\t'
                         f'{entry}{ROW_TAIL}')

    def write(self, data_dir: Path) -> int:
        """Write the worldspace's rows as its input list (pipeline.object_lod.list_path) and stop collecting; how
        many."""
        path = list_path(data_dir, self.world)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(''.join(f'{row}\n' for row in self.rows), encoding='utf-8')
        self.worlds.append(self.world)
        self.world = None
        return len(self.rows)
