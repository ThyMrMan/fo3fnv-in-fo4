"""A head finds its own companion files through the export's layers, and one missing any still gets a face.

See: docs/fork/fo4_facegen_plan.md#head-files
"""

import struct
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.face import fnv_head, hair
from fo4_import.pipeline.export_index import Layered
from fo4_import.spike import fnv_npc, head_parts

MODEL = 'Characters\\Head\\HeadGhoul.NIF'
MEAN = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])


def _layers(tmp_path, egm_in: str = None) -> Layered:
    """meshes of a mod holding MODEL's mesh over a game holding it too, its .egm (one mode, x + 2) in `egm_in`."""
    for name in ('mod', 'game'):
        folder = tmp_path / name / 'meshes' / 'characters' / 'head'
        folder.mkdir(parents=True)
        (folder / 'headghoul.nif').write_bytes(b'nif')
        if name == egm_in:
            egm = fnv_head.EGM_MAGIC + struct.pack('<3I', 3, 1, 0)
            egm = egm.ljust(fnv_head.EGM_HEADER, b'\0') + struct.pack('<f9h', 1.0, *(2, 0, 0) * 3)
            (folder / 'headghoul.egm').write_bytes(egm)
    return Layered((tmp_path / 'mod', tmp_path / 'game'), 'meshes')


@pytest.fixture
def mesh(monkeypatch):
    """Every FNV mesh is one triangle at MEAN."""
    monkeypatch.setattr(fnv_head.NifFormat, 'NiTriBasedGeom', SimpleNamespace)
    points = [SimpleNamespace(x=x, y=y, z=z) for x, y, z in MEAN]
    data = SimpleNamespace(vertices=points, uv_sets=[[SimpleNamespace(u=0, v=0)] * 3], get_triangles=lambda: [(0, 1, 2)])
    monkeypatch.setattr(fnv_head.fnv_file, 'read', lambda path: SimpleNamespace(blocks=[SimpleNamespace(data=data)]))


@pytest.mark.parametrize('egm_in, moved', [('mod', 2.0), ('game', 2.0), (None, 0.0)])
def test_a_mods_head_takes_its_masters_morphs(tmp_path, mesh, egm_in, moved):
    """The .egm of either layer moves the mod's mesh; none, the mean head."""
    text = np.array([1.0] * 50, '<f4').tobytes().hex()
    got = fnv_head.head(_layers(tmp_path, egm_in), MODEL, text, '')
    assert np.array_equal(got.npc, MEAN + (moved, 0, 0)) and np.array_equal(got.mean, MEAN)


def test_a_hair_mesh_with_no_shape_chooses_no_hair(monkeypatch, tmp_path):
    """The Frontier's Vacuus.nif: bald, not a stop."""
    monkeypatch.setattr(hair.fnv_file, 'read', lambda path: SimpleNamespace(blocks=[]))
    monkeypatch.setattr(fnv_npc, 'record', lambda export, kind, form_id: {'Model.MODL': 'vacuus.nif', 'ICON': 'a.dds'})
    choice = head_parts.HeadChoice()
    head_parts._hair(choice, None, tmp_path, SimpleNamespace(npc={'HNAM.Hair': '1'}), [])
    assert choice.hair is None and choice.colour is None


def test_hair_without_its_texture_is_its_color_alone(tmp_path):
    """One opaque texel, darker for a darker HCLR."""
    light, dark = (fnv_npc.drawn_hair(tmp_path / 'none.dds', (v,) * 3) for v in (200, 50))
    assert light.shape == (1, 1, 4) and light[0, 0, 3] == 255 and light[0, 0, 0] > dark[0, 0, 0]
