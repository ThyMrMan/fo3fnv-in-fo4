"""FNV's morphed shapes as shapes skinned to sliding bones (nif.morphs).

See: docs/fork/fo4_pipeline.md#morphs
"""

import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.nif import convert_static as C
from fo4_import.nif.fnv_schema import klass
from fo4_import.nif.morphs import MOST_BONES, Point, as_bones, followed, slide

EXPORT = Path(os.environ.get('F3NV_EXPORT') or Path(__file__).resolve().parents[1] / 'export') / 'FalloutNV.esm'
NEEDS_EXPORT = pytest.mark.skipif(not EXPORT.exists(), reason='no FNV export')
#: FNV controller flags: of a loop that runs by itself, of one play the engine never starts.
LOOPS, LEFTOVER = 72, 76


def _weight(*values):
    """A float interpolator through `values`, one a second."""
    interp, data = klass('NiFloatInterpolator')(), klass('NiFloatData')()
    data.data.keys = [SimpleNamespace(time=float(t), value=v) for t, v in enumerate(values)]
    data.data.num_keys, data.data.interpolation, interp.data = len(values), 1, data
    return interp


def _waving(animated: int = 1):
    """(root, shape) of an FNV mesh whose three-cornered flag lifts two corners, one half as far, and lowers them;
    `animated`: its BSXFlags."""
    root, geom, morph = klass('NiNode')(), klass('NiTriShape')(), klass('NiGeomMorpherController')()
    extra = C.NifFormat.BSXFlags()
    extra.name, extra.integer_data = b'BSX', animated
    root.extra_data_list = [extra]
    corners = [Point(0.0, 0.0, 0.0), Point(10.0, 0.0, 0.0), Point(20.0, 0.0, 0.0)]
    lifts = [Point(0.0, 0.0, 0.0), Point(0.0, 0.0, 4.0), Point(0.0, 0.0, 8.0)]
    geom.name, geom.scale, geom.data, geom.controller = b'Flag', 1.0, klass('NiTriShapeData')(), morph
    geom.rotation.set_identity()
    geom.data.vertices, root.children = corners, [geom]
    morph.flags, morph.stop_time, morph.data = LOOPS, 2.0, klass('NiMorphData')()
    morph.data.morphs = [SimpleNamespace(frame_name=b'Base', vectors=corners),
                         SimpleNamespace(frame_name=b'Lift', vectors=lifts)]
    morph.interpolator_weights = [SimpleNamespace(interpolator=i) for i in (_weight(0.0, 0.0), _weight(0.0, 1.0, 0.0))]
    return root, geom


def test_a_shape_that_waves_by_itself_hangs_on_a_bone_that_does():
    """The corner that lifts half as far is half on it."""
    root, geom = _waving()
    as_bones(root)
    still, lifted = geom.skin_instance.bones
    assert [bone.name for bone in root.children[1:]] == [b'Flag Bend00', b'Flag Bend01'] and still.controller is None
    assert lifted.controller.flags == LOOPS and lifted.controller.stop_time == 2.0
    keys = lifted.controller.interpolator.data.translations.keys
    assert [(k.time, round(k.value.z, 4)) for k in keys] == [(0.0, 0.0), (1.0, 8.0), (2.0, 0.0)]
    weights = {vw.index: round(vw.weight, 4) for vw in geom.skin_instance.data.bone_list[1].vertex_weights}
    assert weights == {1: 0.5, 2: 1.0}


def test_a_morph_nothing_runs_stays_still():
    """A mesh not marked animated, and a morph that plays once without a start."""
    root, geom = _waving(0)
    as_bones(root)
    assert geom.skin_instance is None
    root, geom = _waving()
    geom.controller.flags = LEFTOVER
    as_bones(root)
    assert geom.skin_instance is None


def test_every_path_is_a_blend_of_few():
    """Each row leans on at most three leads, by shares of at most 1 in all, and lies close to its path."""
    rng = np.random.default_rng(7)
    leads = rng.normal(0.0, 20.0, (3, 12, 3))
    shares = rng.dirichlet((1.0, 1.0, 1.0, 1.0), 60)[:, :3]
    paths = np.vstack([leads, np.einsum('vl,lsc->vsc', shares, leads)])
    chosen, weights = followed(paths, 0.05)
    assert len(chosen) <= MOST_BONES and weights.min() >= 0.0
    assert weights.sum(axis=1).max() <= 1.0 + 1e-5 and (weights > 0).sum(axis=1).max() <= 3
    assert np.linalg.norm(np.einsum('vb,bsc->vsc', weights, paths[chosen]) - paths, axis=2).max() <= 0.05


def test_a_straight_slide_needs_only_its_ends():
    """A bend needs one key more."""
    times = np.linspace(0.0, 1.0, 31)
    line = np.column_stack([times * 30.0, times * 0.0, times * 0.0])
    bent = np.column_stack([np.minimum(times, 0.5) * 30.0, times * 0.0, times * 0.0])
    assert [k.time for k in slide(times, line, 0.05).data.translations.keys] == [0.0, 1.0]
    assert [round(k.time, 3) for k in slide(times, bent, 0.05).data.translations.keys] == [0.0, 0.5, 1.0]


def _bends(nif) -> list:
    """The names of FO4 `nif`'s sliding bones."""
    return [nif.strings[body['name']] for kind, body in nif.blocks
            if kind == 'NiNode' and ' Bend' in nif.strings[body['name']]]


@NEEDS_EXPORT
def test_a_sprung_tripwire_falls():
    """Its sequence slides the bones of both halves, which its palette names."""
    nif = C.convert(str(EXPORT / 'meshes/traps/tripwire01.nif')).nif
    sequence = next(body for kind, body in nif.blocks if kind == 'NiControllerSequence')
    driven = {nif.strings[cb['node']] for cb in sequence['blocks']}
    bones = _bends(nif)
    assert {name.split()[0] for name in bones} == {'Left:0', 'Left:1', 'Right:0', 'Right:1'}
    assert {name for name in bones if not name.endswith('Bend00')} <= driven
    skinned = [body for kind, body in nif.blocks if kind == 'BSTriShape' and body['skin'] >= 0]
    assert len(skinned) == 4


@NEEDS_EXPORT
def test_a_bending_shape_keeps_its_switch():
    """The cake's halves are shown and hidden by nodes of their own, which hold the shapes."""
    nif = C.convert(str(EXPORT.parent / 'Fallout3.esm/meshes/clutter/bdayclutter/birthdaycake01fx.nif')).nif
    shapes = {nif.strings[b['name']]: i for i, (k, b) in enumerate(nif.blocks) if k == 'BSTriShape' and b['skin'] >= 0}
    for name in ('Morph_UnExplode', 'BirthdayCake02'):
        node = next(b for k, b in nif.blocks if k == 'NiNode' and nif.strings[b['name']] == name)
        assert shapes[f'{name}:0'] in node['children']


@NEEDS_EXPORT
def test_a_flag_on_cloth_bones_keeps_its_own():
    """The NCR's flag, skinned in FNV."""
    assert not _bends(C.convert(str(EXPORT / 'meshes/clutter/flags/nv_ncr_flag.nif')).nif)
