"""FNV's 3D table scenes for the casino menu: the meshes converted, and a text of what FO4 meshes cannot carry.

An FNV minigame NIF holds its own camera and lights, which the mesh
converter drops. scene_text() reads them and writes the lines F3NV.dll's
scene3d.cpp builds the scene from.

See: docs/fork/fo4_casino_plan.md#scene-text
"""

import math
from pathlib import Path

import numpy as np

from fo4_import.nif import fnv_file
from fo4_import.nif.collision import node_transform
from fo4_import.pipeline.export_index import export_file
from fo4_import.spike.statics import write_assets
from pyffi.formats.nif import NifFormat

FOLDER = 'terminals\\nv_blackjack\\'
#: The blackjack test scene's meshes by the name the menu plays them under; the first holds the camera and lights.
TEST_MODELS = {'table': FOLDER + 'nv_blackjack-table.nif', 'hand1': FOLDER + 'nv_blackjack-hand1.nif'}
#: The converted table's two hand arrows, which FNV hides until a hand is played (HideArrowNodes, @fnv 0x00739AD0).
TEST_HIDDEN = ('Hand1_Arrow:0', 'Hand1_Arrow:0@#2')
#: How far a scene light reaches: FO4's lockpicking light's radius. FNV's do not fade (constant attenuation 1 alone).
LIGHT_RADIUS = 480.0


def _nodes(root, kind) -> list:
    """FNV `root`'s blocks of class `kind`, each once, in file order."""
    return list({id(b): b for b in root.tree() if isinstance(b, kind)}.values())


def _placed(node, root) -> tuple:
    """(rotation, position) of FNV `node` in `root`: rotation @ v + position."""
    position, rotation, _ = node_transform(node, root)
    return np.array(rotation).reshape(3, 3), np.array(position)


def _line(key: str, values) -> str:
    """A scene text line of numbers, to 5 places."""
    return ' '.join([key, *(f'{float(v):.5f}' for v in values)])


def camera_lines(root) -> list:
    """The `fov` and `view` lines of FNV scene `root`'s one camera. It looks along its X axis, Y up and Z right;
    FO4's menu renderer looks along Y from the origin, Z up and X right."""
    camera, = _nodes(root, NifFormat.NiCamera)
    rotation, eye = _placed(camera, root)
    ahead, up, right = rotation.T
    axes = np.array([right, ahead, up])
    return [_line('fov', [2 * math.degrees(math.atan(camera.frustum_top))]),
            _line('view', [*axes.T.ravel(), *(-axes @ eye)])]


def light_lines(root) -> list:
    """A `light` line per point light of FNV `root`, in the scene's space."""
    return [_line('light', [*_placed(light, root)[1], light.diffuse_color.r, light.diffuse_color.g,
                            light.diffuse_color.b, LIGHT_RADIUS, light.dimmer])
            for light in _nodes(root, NifFormat.NiPointLight)]


def scene_text(export_dir: Path, models: dict, hidden: tuple, data_dir: Path) -> str:
    """The scene of FNV `models` ({name: mesh}), the nodes `hidden` not drawn, its meshes converted into `data_dir`;
    '' when the export lacks one."""
    files = [export_file(export_dir, 'meshes', model) for model in models.values()]
    if not all(path.is_file() for path in files):
        return ''
    root = fnv_file.read(str(files[0])).roots[0]
    made = {name: write_assets(export_dir, model, data_dir)[0] for name, model in models.items()}
    return '\n'.join([*camera_lines(root), *light_lines(root), *(f'model {name} {path}' for name, path in made.items()),
                      *(f'hide {node}' for node in hidden)])
