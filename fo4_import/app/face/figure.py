"""FNV's own head of an NPC, as FNV draws it, as preview Parts on Fallout 4's head: the race's head, mouth, teeth, tongue
and eyes, the hair without a hat, brows and beard, each moved by its own FaceGen morphs (.egm).

See: docs/fork/fo4_face_viewer.md#sides
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from fo4_import.app.preview.materials import MAX_SIZE, Surface, Texture, decode
from fo4_import.app.preview.scene import Part
from fo4_import.face import hair
from fo4_import.face.fnv_head import coefficients, head_file, read_egm
from fo4_import.face.reshape import surface_normals, welded
from fo4_import.nif.hair_mesh import two_sided
from fo4_import.pipeline.export_index import asset_root
from fo4_import.spike import fnv_npc

#: The race's part keys after its head: mouth, lower teeth, upper teeth, tongue; left and right eye.
MOUTH, EYES = (2, 3, 4, 5), (6, 7)
#: Alpha from which a texel of FNV's hair hides what is behind it; the rest is blended over (convert_static's).
SOLID = 247


# ---------------------------------------------------------------------------
# Meshes
# ---------------------------------------------------------------------------

@dataclass
class Mesh:
    """An FNV head part's shape: points, normals, UVs, triangles, and its texture set's base texture."""
    points: np.ndarray
    normals: np.ndarray
    uvs: np.ndarray
    triangles: np.ndarray
    base: str


def read(export: Path, model: str, npc: dict) -> Mesh:
    """`export`'s head part mesh `model` (its hatless shape), moved by FNV NPC `npc`'s FaceGen where it has morphs."""
    path, meshes = fnv_npc.asset(export, 'meshes', model), asset_root(export, 'meshes')
    points, triangles, uvs, base = hair.fnv_shape(path)
    normals = np.array([(n.x, n.y, n.z) for n in hair.part_shapes(path)[0].data.normals])
    for egm in (head_file(meshes, model, '.egm'), head_file(meshes, model, 'nohat.egm')):
        if egm.is_file():
            points = points + morphs(egm, npc, len(points))
            break
    return Mesh(points, normals, uvs, triangles, base)


def morphs(egm: Path, npc: dict, count: int) -> np.ndarray:
    """How far `egm` moves each of `count` vertices for `npc`'s FGGS and FGGA."""
    sym, asym = read_egm(egm.read_bytes(), count)
    return sum(np.tensordot(coefficients(npc.get(key, ''), len(modes)), modes, 1)
               for key, modes in (('FGGS', sym), ('FGGA', asym)))


# ---------------------------------------------------------------------------
# Textures
# ---------------------------------------------------------------------------

def picture(colors: np.ndarray) -> Texture:
    """RGB or RGBA values 0..255 as a preview Texture no larger than MAX_SIZE."""
    whole = colors if colors.shape[2] == 4 else np.dstack([colors, np.full(colors.shape[:2], 255.0)])
    image = Image.fromarray(np.clip(np.rint(whole), 0, 255).astype(np.uint8), 'RGBA')
    image.thumbnail((MAX_SIZE, MAX_SIZE))
    return Texture(image.width, image.height, image.tobytes())


def loaded(path: Path) -> 'Texture | None':
    """The texture at `path`; None without one."""
    return decode(path.read_bytes()) if path.is_file() else None


def bumps(path: Path) -> 'Texture | None':
    """The normal map of the FNV texture at `path`."""
    return loaded(path.with_name(path.stem + '_n.dds'))


# ---------------------------------------------------------------------------
# The head
# ---------------------------------------------------------------------------

class Theirs:
    """FNV NPC `edid`'s head: `parts` and `surfaces` (hair, brows and beard named in `hairs`), and `face`, the
    FNV head's (points, triangles) in the FO4 head's space."""

    def __init__(self, export: Path, edid: str, fo4_face: np.ndarray):
        """From `export`, placed on the FO4 face `fo4_face` (its vertices)."""
        self.export, self.at = export, fnv_npc.frame(export, edid, fo4_face)
        self.parts, self.surfaces, self.hairs = [], [], set()
        self.face = self.at.to_fo4(self.at.fnv.npc), self.at.fnv.triangles
        self._skin(edid)
        self._race_parts()
        self._hair()

    def add(self, name: str, mesh: Mesh, surface: Surface, smooth: bool = True) -> None:
        """Add `mesh` placed on the FO4 head, lit by its own surface (`smooth`), else by its stored normals."""
        points, tris = self.at.to_fo4(mesh.points), mesh.triangles.astype(np.int64)
        turned = self.at.to_fo4(mesh.normals) - self.at.to_fo4(np.zeros(3))
        normals = surface_normals(points, tris, welded(points)) if smooth else turned
        normals = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
        self.parts.append(Part(name, points.astype(np.float32), normals.astype(np.float32),
                               mesh.uvs.astype(np.float32), tris.astype(np.uint32)))
        self.surfaces.append(surface)

    def _drawn(self, form_id: str) -> bool:
        """Whether HAIR `form_id`'s mesh holds a shape."""
        model = fnv_npc.record(self.export, 'HAIR', form_id)['Model.MODL']
        return bool(hair.part_shapes(fnv_npc.asset(self.export, 'meshes', model)))

    def _two_sided(self, model: str) -> bool:
        """Whether FNV draws head part mesh `model` from behind too."""
        return two_sided(fnv_npc.asset(self.export, 'meshes', model))

    def _skin(self, edid: str) -> None:
        """The head in its race's skin with the NPC's FaceGen color."""
        fnv, (stock, offset, race) = fnv_npc.fnv_face(self.export, edid)
        skin = stock + offset + (0 if race is None else race)
        texture = fnv_npc.asset(self.export, 'textures', fnv_npc.first(self.at.race[self.at.part + '.Texture']))
        shine = picture(fnv_npc.fnv_shine(self.export, edid))
        self.add('Head', Mesh(fnv.npc, np.zeros_like(fnv.npc), fnv.uvs, fnv.triangles, ''),
                 Surface(picture(skin), bumps(texture), shine, -1, False, False))

    def _race_parts(self) -> None:
        """The mouth, teeth, tongue and eyes."""
        race, sex, npc = self.at.race, self.at.part.split('[')[0], self.at.npc
        eyes = fnv_npc.record(self.export, 'EYES', npc['ENAM.Eyes'])['ICON'] if 'ENAM.Eyes' in npc else ''
        for index in MOUTH + EYES:
            key = f'{sex}[{index}]'
            if key + '.Model' not in race:
                continue
            mesh = read(self.export, fnv_npc.first(race[key + '.Model']), npc)
            icon = eyes if index in EYES else fnv_npc.first(race.get(key + '.Texture', ''))
            path = fnv_npc.asset(self.export, 'textures', icon) if icon else fnv_npc.asset(self.export, '', mesh.base)
            self.add(key, mesh, Surface(loaded(path), None, None, -1, False, False))

    def _hair(self) -> None:
        """The hair, brows, beard and any worn part (an eyepatch)."""
        npc = self.at.npc
        if 'HNAM.Hair' in npc and self._drawn(npc['HNAM.Hair']):
            worn = fnv_npc.record(self.export, 'HAIR', npc['HNAM.Hair'])
            path = fnv_npc.asset(self.export, 'textures', worn['ICON'])
            maps = picture(fnv_npc.hair_rgb(path, npc)), bumps(path), None
            mesh, both = read(self.export, worn['Model.MODL'], npc), self._two_sided(worn['Model.MODL'])
            self.hairs.add(worn['EditorID'])
            for cut, blend in ((SOLID, False), (-1, True)):
                self.add(worn['EditorID'], mesh, Surface(*maps, cut, blend, both), smooth=False)
        for part, edid, model in fnv_npc.owned_parts(self.export, int(npc['FormID'], 16)):
            mesh = read(self.export, model, npc)
            path = fnv_npc.asset(self.export, '', fnv_npc.part_texture(self.export, part) or mesh.base)
            drawn = fnv_npc.hair_drawn(fnv_npc.asset(self.export, 'meshes', model))
            shown = picture(fnv_npc.hair_rgb(path, npc)) if drawn else loaded(path)
            self.hairs |= {edid} if drawn else set()
            self.add(edid, mesh, Surface(shown, bumps(path), None, -1, drawn, self._two_sided(model)), smooth=not drawn)
