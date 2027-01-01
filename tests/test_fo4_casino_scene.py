"""The casino's 3D table test: FNV's camera and lights as scene text, and the names F3NV.dll, the movie and Papyrus share.

See: docs/fork/fo4_casino_plan.md#phase-3d
"""

import math
import re
from pathlib import Path

import numpy as np
import pytest
from pyffi.formats.nif import NifFormat

from fo4_import.casino import movie, records, scene
from fo4_import.nif import file as nif_file

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / 'export' / 'FalloutNV.esm'
RUNTIME = ROOT / 'fo4_runtime' / 'fo4_condition'
SCREEN = (movie.SOURCES / 'f3nv' / 'casino' / 'SceneScreen.as').read_text(encoding='utf-8')
DOCUMENT = (movie.SOURCES / 'F3NV_Casino.as').read_text(encoding='utf-8')
BANK = (ROOT / 'script_convert' / 'static_scripts' / 'fallout4' / 'F3NV_Casino.psc').read_text(encoding='utf-8')
DLL, NATIVES, PLUGIN, BUILD = ((RUNTIME / name).read_text(encoding='utf-8')
                               for name in ('scene3d.cpp', 'gfx.cpp', 'plugin.cpp', 'build.bat'))


# ---------------------------------------------------------------------------
# FNV's camera and lights
# ---------------------------------------------------------------------------


def _placed(block, at: tuple, degrees: float):
    """`block` at `at`, turned about Z (FNV's row-vector matrix)."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    block.translation.x, block.translation.y, block.translation.z = at
    block.scale = 1.0
    for cell, value in zip(('11', '12', '13', '21', '22', '23', '31', '32', '33'), (c, s, 0, -s, c, 0, 0, 0, 1)):
        setattr(block.rotation, f'm_{cell}', value)
    return block


def _scene():
    """An FNV scene: a camera under a turned node, as the blackjack table's, and a light."""
    root, holder = _placed(NifFormat.NiNode(), (0, 0, 0), 0), _placed(NifFormat.NiNode(), (10, 20, 30), 90)
    camera, light = _placed(NifFormat.NiCamera(), (1, 2, 3), 0), _placed(NifFormat.NiPointLight(), (5, 6, 7), 0)
    camera.frustum_top = math.tan(math.radians(15))
    light.diffuse_color.r, light.diffuse_color.g, light.diffuse_color.b, light.dimmer = 1.0, 0.5, 0.25, 0.75
    root.add_child(holder)
    root.add_child(light)
    holder.add_child(camera)
    return root


def _viewed(line: str, at: tuple) -> np.ndarray:
    """`at` through a `view` line, as scene3d.cpp's Placed reads it."""
    numbers = np.array([float(n) for n in line.split()[1:]])
    return np.array(at) @ numbers[:9].reshape(3, 3) + numbers[9:]


def test_the_view_puts_fnvs_camera_at_the_origin_looking_along_y():
    """FNV's camera looks along its X axis, Y up and Z right: here the world's +Y after the holder's quarter turn."""
    fov, view = scene.camera_lines(_scene())
    assert fov == 'fov 30.00000'
    eye = np.array((8, 21, 33))
    assert _viewed(view, eye) == pytest.approx((0, 0, 0), abs=1e-3)
    assert _viewed(view, eye + (0, 7, 0)) == pytest.approx((0, 7, 0), abs=1e-3)
    assert _viewed(view, eye + (-7, 0, 0)) == pytest.approx((0, 0, 7), abs=1e-3)
    assert _viewed(view, eye + (0, 0, 7)) == pytest.approx((7, 0, 0), abs=1e-3)


def test_a_light_keeps_fnvs_place_color_and_dimmer():
    """Position, color, our radius, dimmer."""
    assert scene.light_lines(_scene()) == ['light 5.00000 6.00000 7.00000 1.00000 0.50000 0.25000 480.00000 0.75000']


def test_a_missing_mesh_gives_no_scene(tmp_path):
    """The bank's property is '' then, and the test screen says it failed."""
    assert scene.scene_text(tmp_path, scene.TEST_MODELS, scene.TEST_HIDDEN, tmp_path) == ''


@pytest.mark.skipif(not EXPORT.is_dir(), reason='no FalloutNV.esm export')
def test_the_blackjack_scene_converts_with_its_cards_and_arrows(tmp_path):
    """FNV's table and first hand: the field of view and lights, the nodes hidden and the sequences dealt are there."""
    lines = scene.scene_text(EXPORT, scene.TEST_MODELS, scene.TEST_HIDDEN, tmp_path).split('\n')
    keys = [line.split(' ')[0] for line in lines]
    assert keys == ['fov', 'view', *['light'] * 3, *['model'] * 2, *['hide'] * 2]
    assert float(lines[0].split()[1]) == pytest.approx(26.23, abs=0.01)
    table, hand = ((tmp_path / 'Meshes' / line.split(' ', 2)[2]).read_bytes() for line in lines[5:7])
    assert set(scene.TEST_HIDDEN) <= set(nif_file.read(table).strings)
    cards = int(re.search(r'CARDS:int = (\d+);', SCREEN)[1])
    assert {f'Hand1_0{n}' for n in range(1, cards + 1)} <= set(nif_file.sequence_names(hand))


# ---------------------------------------------------------------------------
# The names the DLL, the movie and Papyrus share
# ---------------------------------------------------------------------------


def test_the_dll_reads_every_line_the_converter_writes():
    """The scene text's keys are the DLL's."""
    wrote = {'fov', 'view', 'light', 'model', 'hide'}
    assert set(re.findall(r'key == "(\w+)"', DLL)) == wrote
    source = Path(scene.__file__).read_text(encoding='utf-8')
    assert wrote == set(re.findall(r"_line\('(\w+)'", source)) | set(re.findall(r"f'(model|hide) \{", source))


def test_the_dll_builds_and_runs_scenes():
    """build.bat compiles scene3d.cpp; plugin.cpp starts it with F4SE's tasks."""
    assert ' scene3d.cpp ' in BUILD and 'RunScenes(g_tasks);' in PLUGIN


def test_the_movie_calls_only_natives_the_dll_registers():
    """And reads the DLL's states by the same numbers."""
    called = set(re.findall(r'dll\.(\w+)\(', SCREEN))
    assert called == {'SceneOpen', 'ScenePlay', 'SceneState'}
    assert called <= set(re.findall(r'RegisterFunction<\w+>\(plugin, movie, "(\w+)"\);', NATIVES))
    header = (RUNTIME / 'condition.h').read_text(encoding='utf-8')
    states = re.search(r'kSceneClosed = (\d), kSceneShown = (\d), kSceneFailed = (\d)', header).groups()
    assert [re.search(rf'{name}:int = (\d);', SCREEN)[1] for name in ('LOADING', 'SHOWN', 'FAILED')] == list(states)


def test_the_test_plays_the_scene_texts_hand():
    """ScenePlay names the model as the scene text does."""
    played = set(re.findall(r'ScenePlay\("(\w+)"', SCREEN))
    assert played and played <= set(scene.TEST_MODELS)


def test_the_backdrop_goes_only_while_a_scene_shows():
    """A failed scene keeps the dark backdrop, and a game's screen brings it back."""
    assert 'backdrop.visible = state != SHOWN;' in SCREEN and 'back.visible = true;' in DOCUMENT


def test_papyrus_hands_the_scene_over_and_hears_how_it_went():
    """The bank's property is the one the build fills; every event is unregistered first, so each has its place."""
    assert 'String Property TestScene Auto Const' in BANK and 'args[0] = TestScene' in BANK
    assert "'TestScene': ('string', " in Path(records.__file__).read_text(encoding='utf-8')
    assert '"root1.OpenScene", args)' in BANK and 'public function OpenScene(text:String, light:Number)' in DOCUMENT
    assert 'send("F3NV_CasinoScene", state)' in SCREEN and 'Function OnMenuScene(Int aiState)' in BANK
    listed = re.findall(r'events\[(\d+)\] = "(\w+)"', BANK)
    size = int(re.search(r'String\[\] events = new String\[(\d+)\]', BANK)[1])
    assert [int(i) for i, _ in listed] == list(range(size))
    assert {name for _, name in listed} == set(re.findall(r' RegisterForExternalEvent\("(\w+)", ', BANK))
