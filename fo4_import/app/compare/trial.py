"""One version of an object converted as a build converts it, into a trial folder its layers share, and read back to draw.

See: docs/fork/fo4_model_compare.md#trials
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fo4_import.app.compare.library import Version
from fo4_import.app.files import loose_file
from fo4_import.app.preview import scene
from fo4_import.app.preview.materials import Materials
from fo4_import.nif.convert_static import PREFIX
from fo4_import.pipeline.elric_cache import mesh_bytes
from fo4_import.pipeline.export_index import OVERLAY_ENV
from fo4_import.spike.statics import write_assets

#: Longest side of a texture drawn here: a 2K one whole.
LARGEST = 2048


class Loose:
    """The loose files of one folder, looked up as app.files.Files does, without an index."""

    def __init__(self, folder: Path):
        """Read from `folder`."""
        self.folder = folder

    def read(self, path: str) -> 'bytes | None':
        """The bytes at Data path `path`, or None."""
        found = loose_file([self.folder], path)
        return found.read_bytes() if found else None


@dataclass
class Shown:
    """A version ready to draw: its parts and surfaces, its triangle count, and its texels per unit (texture_detail)."""
    parts: list
    surfaces: list
    triangles: int
    detail: float


def folder_of(out: Path, version: Version) -> Path:
    """The trial folder of `version`'s layers under `out`."""
    return Path(out) / 'trials' / re.sub(r'[^\w. -]+', '_', version.folder).strip(' .')


def mesh_of(out: Path, version: Version) -> Path:
    """Where convert() leaves `version`'s mesh."""
    return folder_of(out, version) / 'Meshes' / PREFIX / version.model


def convert(export: Path, out: Path, version: Version) -> str:
    """Convert `version` into its trial folder, without collision, unless it is there; '' or why it failed."""
    target = mesh_of(out, version)
    if target.is_file():
        return ''
    os.environ[OVERLAY_ENV] = os.pathsep.join(map(str, version.layers))
    try:
        write_assets(export, version.model, folder_of(out, version))
        made = mesh_bytes(target)
    except Exception as error:
        return f'{type(error).__name__}: {error}'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(made)
    return ''


def shown(out: Path, version: Version) -> Shown:
    """`version` read from its trial folder, its glows and beams left out."""
    files = Loose(folder_of(out, version))
    materials = Materials(files, LARGEST)
    parts = [p for p in scene.load(mesh_of(out, version).read_bytes()) if not p.glow and len(p.triangles)]
    sizes = [_size(files, materials, part) for part in parts]
    return Shown(parts, [materials.surface(p) for p in parts], sum(len(p.triangles) for p in parts),
                 texture_detail(parts, sizes))


def _size(files: Loose, materials: Materials, part) -> tuple:
    """(width, height) of `part`'s color texture as it is on disk; (0, 0) without one."""
    path = materials.diffuse_path(part)
    raw = path and files.read(path) or b''
    return (int.from_bytes(raw[16:20], 'little'), int.from_bytes(raw[12:16], 'little')) if raw[:4] == b'DDS ' else (0, 0)


def texture_detail(parts: list, sizes: list) -> float:
    """The texels a game unit gets on the middle one of `parts`' surface, by area, with color textures of `sizes`."""
    area, texels = [np.zeros(0)], [np.zeros(0)]
    for part, (width, height) in zip(parts, sizes):
        tris = part.triangles.astype(np.int64)
        p, uv = part.positions.astype(float)[tris], part.uvs.astype(float)[tris]
        own = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
        a, b = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
        real = own > 1e-6
        area.append(own[real])
        texels.append(np.sqrt(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])[real] * width * height / own[real]))
    area, texels = np.concatenate(area), np.concatenate(texels)
    if not len(area):
        return 0.0
    order = np.argsort(texels)
    return float(texels[order][np.searchsorted(np.cumsum(area[order]), area.sum() / 2)])
