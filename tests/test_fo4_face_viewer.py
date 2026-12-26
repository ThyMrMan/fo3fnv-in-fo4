"""fo4_import.app.face and face.reshape: stored normals following a shape, the measures, and what each head shows."""

import io
import json
from dataclasses import asdict
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from fo4_import.app.face import measure as M
from fo4_import.app.face.session import FNV, Session, drawn
from fo4_import.app.face.trial import GEOM_DIR, KEPT, LOOKS, PLUGIN, UNSHAPED, Trial
from fo4_import.app.files import key
from fo4_import.app.preview import render as RD
from fo4_import.app.preview.materials import MAX_SIZE, Materials, Surface, Texture, decode
from fo4_import.app.preview.scene import Part
from fo4_import.face import reshape as RS
from fo4_import.nif import blocks as K
from fo4_import.nif import file as F

ATTRS = K.VA_VERTEX | K.VA_UV | K.VA_NORMAL | K.VA_TANGENT
#: Two triangles over an edge whose two points are stored twice, as at a UV seam.
SQUARE = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], float)


# ---------------------------------------------------------------------------
# Heads to work on
# ---------------------------------------------------------------------------

def _head(points: np.ndarray, name: str = 'MaleHeadHuman') -> bytes:
    """A FaceGeom NIF of one part: triangles of `points` in threes, normals +Z, tangents +X, bitangents +Y."""
    vertices = [{'position': tuple(p), 'bitangent_x': 0.0, 'uv': (0.0, 0.0), 'normal': (128, 128, 255),
                 'bitangent_y': 255, 'tangent': (255, 128, 128), 'bitangent_z': 128} for p in points]
    shape = {'name': 0, 'extra': [], 'controller': -1, 'flags': 0, 'translation': (0.0, 0.0, 0.0),
             'rotation': (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0), 'scale': 1.0, 'collision': -1,
             'bound': (0.0, 0.0, 0.0, 1.0), 'skin': -1, 'shader': -1, 'alpha_property': -1,
             'vertex_desc': ATTRS << 44 | 5, 'vertices': vertices,
             'triangles': [(i, i + 1, i + 2) for i in range(0, len(points), 3)]}
    nif = F.NifFile(strings=[name])
    nif.blocks = [('BSSubIndexTriShape', K.pack_tri_shape(shape))]
    return F.write(nif)


def _stored(nif: bytes) -> np.ndarray:
    """The face's stored normals, tangents and bitangents."""
    return RS.vectors(RS.face_part(nif))


# ---------------------------------------------------------------------------
# Normals following the shape
# ---------------------------------------------------------------------------

def test_vectors_round_trip():
    """Writing back what vectors() read leaves the bytes alone, and it reads the three axes."""
    raw = RS.face_part(_head(SQUARE))
    stored = RS.vectors(raw)
    assert np.allclose(stored[:, 0], np.eye(3)[[2, 0, 1]], atol=0.01)
    assert RS.with_vectors(raw, stored) == raw


def test_relit_leaves_an_unmoved_head_alone():
    """A head standing where the unshaped one does keeps its bytes."""
    head = _head(SQUARE)
    assert RS.relit(head, head) == head


def test_relit_turns_the_normals_with_the_head():
    """A head turned 90 degrees about X has its normals turned the same."""
    turned = SQUARE @ np.array([(1, 0, 0), (0, 0, 1), (0, -1, 0)], float)
    stored = _stored(RS.relit(_head(turned), _head(SQUARE)))
    assert np.allclose(stored[0], (0, -1, 0), atol=0.02)
    assert np.allclose(stored[1], (1, 0, 0), atol=0.02) and np.allclose(stored[2], (0, 0, 1), atol=0.02)


def test_relit_turns_a_seams_two_copies_alike():
    """Points stored twice at a seam end on the same normal, so no crease shows."""
    bent = SQUARE.copy()
    bent[4, 2] = 1.0
    normals = _stored(RS.relit(_head(bent), _head(SQUARE)))[0]
    assert np.allclose(normals[1], normals[3]) and np.allclose(normals[2], normals[5])
    assert not np.allclose(normals[0], normals[4], atol=0.1)


def test_moved_takes_the_other_heads_places_and_light():
    """moved() gives the other head's positions and normals, and refuses a head of other parts."""
    turned = RS.relit(_head(SQUARE[:, [0, 2, 1]]), _head(SQUARE))
    assert not np.allclose(_stored(turned)[0], _stored(_head(SQUARE))[0])
    assert RS.moved(_head(SQUARE), turned) == turned
    with pytest.raises(ValueError):
        RS.moved(_head(SQUARE), _head(SQUARE[:3]))


# ---------------------------------------------------------------------------
# The measures
# ---------------------------------------------------------------------------

def _measured_session(share: float) -> SimpleNamespace:
    """A session whose Reshaped face is raised toward FNV's, and Today's `share` of the way there."""
    square, up = SQUARE + (0, 1, 0), np.array((0, 0, 1.0))
    nifs = {UNSHAPED: _head(square), 'Reshaped': _head(square + up), 'Today': _head(square + share * up)}
    theirs = SimpleNamespace(face=(square + up, np.array([(0, 1, 2), (3, 4, 5)])))
    return SimpleNamespace(nifs=nifs, theirs=theirs)


@pytest.mark.parametrize('share', [0.0, 0.25, 1.0, -0.5])
def test_held_is_the_share_of_the_way_there(share):
    """`held` is negative for a look moved away; `off` is what is left to go."""
    found = M.measured(_measured_session(share), 'Today')
    assert found.held == pytest.approx(1 - abs(1 - share), abs=1e-3)
    assert found.off == pytest.approx(1 - share, abs=0.05)


# ---------------------------------------------------------------------------
# What is shown
# ---------------------------------------------------------------------------

def _part(name: str, **extra) -> Part:
    """A one-triangle part."""
    zero = np.zeros((3, 3), np.float32)
    return Part(name, zero, zero, zero[:, :2], np.array([(0, 1, 2)], np.uint32), **extra)


def test_show_drops_hair_and_colors():
    """Without hair both sides lose theirs; without colors a solid part is gray and a cut-out one keeps its own."""
    paint = Texture(1, 1, b'\x01\x02\x03\xff')
    session = object.__new__(Session)
    session.trial = Trial('A', 'A', False, False, 0.0, ['Wig'], [])
    session.theirs = SimpleNamespace(hairs={'Mop'})
    surfaces = [Surface(paint, None, None, -1, False, False), Surface(paint, None, None, 90, False, True)]
    session.heads = {FNV: ([_part('Head'), _part('Mop')], surfaces), 'Today': ([_part('Face'), _part('Wig')], surfaces)}
    for head, kept in ((FNV, 'Head'), ('Today', 'Face')):
        assert [p.name for p in session.show(head, hair=False)[0]] == [kept]
    solid, cut = session.show('Today', colors=False)[1]
    assert solid.diffuse is None and cut.diffuse is paint


def test_shadow_and_shine_parts_are_not_drawn():
    """An effect part and a mirroring one are left out."""
    assert drawn(_part('Face')) and not drawn(_part('Shadow', effect=True)) and not drawn(_part('Wet', mirror=True))


def test_each_look_reads_its_own_head(tmp_path):
    """A trial's looks lie in folders of their own, nif() gives each one's head, and one short a look is not kept."""
    trial = Trial('A', 'A', False, False, 0.0, [], [])
    (tmp_path / 'A').mkdir()
    (tmp_path / 'A' / KEPT).write_text(json.dumps(asdict(trial)), encoding='utf-8')
    for name, under in LOOKS:
        assert Trial.load(tmp_path, 'A') is None
        folder = tmp_path / 'A' / under / GEOM_DIR / PLUGIN
        folder.mkdir(parents=True)
        (folder / '00000801.nif').write_bytes(name.encode())
    assert [trial.nif(tmp_path, under).decode() for _, under in LOOKS] == [name for name, _ in LOOKS]
    assert Trial.load(tmp_path, 'A') == trial


# ---------------------------------------------------------------------------
# The preview
# ---------------------------------------------------------------------------

def test_a_faces_own_texture_paths_are_found():
    """A FaceGen head names its textures from `Data`, which the indexes leave out."""
    assert key('Data\\Textures\\Actors\\A_d.dds') == key('textures/actors/a_d.dds') == 'textures\\actors\\a_d.dds'


def test_a_parts_own_palette_row_and_tint_are_used(monkeypatch):
    """With no material file, hair takes the shader's palette row and skin its tint."""
    monkeypatch.setattr(Materials, 'texture', lambda self, path, whole=False: Texture(1, 1, bytes((100, 100, 100, 255))))
    hair = Materials(None).surface(_part('Hair', textures=['a', '', '', 'pal'], palette_row=0.4))
    skin = Materials(None).surface(_part('Skin', textures=['a'], tint=(1.0, 0.2, 0.2, 1.0)))
    assert hair.palette is not None and hair.palette_row == 0.4 and skin.palette is None
    assert skin.diffuse.rgba[0] > skin.diffuse.rgba[1]


def test_a_palette_keeps_every_row_and_a_map_is_scaled():
    """A tall image is scaled down, but not a palette: its rows are colors."""
    out = io.BytesIO()
    Image.new('RGBA', (4, 8 * MAX_SIZE)).save(out, 'DDS')
    assert decode(out.getvalue()).height == MAX_SIZE and decode(out.getvalue(), whole=True).height == 8 * MAX_SIZE


def test_camera_about_holds_the_view_and_light_swings_alone():
    """`about` stands for the model's own bounds, and swinging the light leaves the view."""
    about = (np.array([1.0, 2.0, 3.0]), 2.0)
    held, eye, light = RD.matrices(np.zeros(3), 9.0, RD.Camera(about=about), 1.0)
    assert np.allclose(held, RD.matrices(*about, RD.Camera(), 1.0)[0])
    same, _, swung = RD.matrices(np.zeros(3), 9.0, RD.Camera(about=about, light=50), 1.0)
    assert np.allclose(held, same) and not np.allclose(light, swung) and np.linalg.norm(eye - about[0]) > 2
