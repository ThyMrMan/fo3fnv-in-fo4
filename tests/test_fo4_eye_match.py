"""FO4 eyes are picked by the iris's color and the white's redness, and a mod's own eyes keep their ids.

See: docs/fork/fo4_spikes.md#eye-match
"""

from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.base.install import FALLOUT4_ESM
from fo4_import.face import hair
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import fnv_npc
from fo4_import.spike import own_heads as OH
from fo4_import.spike.npcs import head_assets
from tests.test_fo4_faces_audit import EXPORT

#: FNV's own eyes and the FO4 eyes each should get, either sex.
WANTED = {'EyeDarkBrown': 'Brown', 'EyeDefault': 'Amber', 'EyeBlue': 'Blue', 'EyeGreen': 'Green',
          'EyeRaider': 'BlueBloodshot'}
needs_game = pytest.mark.skipif(not (EXPORT / 'EYES.txt').exists() or not FALLOUT4_ESM.exists(),
                                reason='needs the FNV export and Fallout4.esm')


def _painted(layout: tuple, iris: tuple, white: tuple) -> np.ndarray:
    """A 256 px eye texture of `layout`: `white` with an `iris` disc and a black pupil, its top half in shadow."""
    (u, v), (inner, outer), _ = layout
    y, x = (np.mgrid[0:256, 0:256] + 0.5) / 256
    out, far = np.zeros((256, 256, 4), np.uint8), np.hypot(x - u, y - v)
    out[...] = (*white, 255)
    out[far < (outer + layout[2][0]) / 2] = (*iris, 255)
    out[far < inner * 0.9] = (0, 0, 0, 255)
    out[y < v - 0.02, :3] //= 8
    return out


@pytest.mark.parametrize('layout', [hair.FNV_EYE, hair.FO4_EYE])
def test_eye_look_reads_the_iris_and_the_white_only(layout):
    """The look is the iris's own Lab, free of pupil, white and shadow, then the white's weighted redness."""
    iris, white = (60, 90, 40), (180, 120, 110)
    look = hair.eye_look(_painted(layout, iris, white), layout)
    assert np.allclose(look[:3], hair.lab(np.array(iris))[0], atol=0.5)
    assert look[3] == pytest.approx(hair.WHITE_WEIGHT * hair.lab(np.array(white))[0][1], abs=0.5)


def test_eye_look_takes_a_one_texel_texture():
    """A mod's plain texture has a look too, not a mean of nothing."""
    assert np.isfinite(hair.fnv_eye_look(np.full((1, 1, 4), 255, np.uint8))).all()


@needs_game
def test_fnvs_own_eyes_get_their_color_in_both_sexes():
    """Each of FNV's stock eyes gets WANTED's, and only the raiders' get bloodshot ones."""
    assets = head_assets(FALLOUT4_ESM.read_bytes())
    eyes = {r['EditorID']: r for r in export_records(EXPORT, 'EYES')}
    for edid, wanted in WANTED.items():
        look = hair.fnv_eye_look(hair.image(fnv_npc.asset(EXPORT, 'textures', eyes[edid]['ICON'])))
        for female, sex in ((False, 'Male'), (True, 'Female')):
            got = assets.edid(hair.best_eyes(assets, female, look))
            assert got.lower() == f'{sex}EyesHuman{wanted}'.lower()


def test_a_mods_own_eyes_hand_the_ledger_every_key_they_had(monkeypatch):
    """Whichever vanilla eyes are picked, the key is the same and `legacy` names each old one of that sex."""
    asked = []
    writer = SimpleNamespace(derive_formid=lambda site, key, legacy: asked.append((key, legacy)) or len(asked),
                             add_record=lambda sig, record: None)
    monkeypatch.setattr(OH.fnv_npc, 'record', lambda *_: {'FormID': '01000ABC', 'EditorID': 'Eye', 'ICON': 'e.dds'})
    monkeypatch.setattr(OH, '_archive_dds', lambda assets, path: b'')
    monkeypatch.setattr(OH, 'copy_record', lambda *args, **kwargs: b'')
    tnam = {b'TNAM': [b'\x09\0\0\0'], b'DATA': [b'\x03']}
    assets = SimpleNamespace(parts={0x10: tnam, 0x20: tnam}, texture_sets={9: {b'TX00': [b'x']}},
                             candidates=lambda kind, female: [0x10, 0x20])
    for picked in (0x10, 0x20):
        heads = object.__new__(OH.OwnHeads)
        heads.made, heads.export_dir = {}, None
        heads.builder = SimpleNamespace(writer=writer, counts={"HDPT (a mod's own head)": 0, "TXST (a mod's own head)": 0})
        heads._write_texture = heads._eye_rgba = heads._fo4 = lambda *_: None
        heads._eyes({'ENAM.Eyes': '01000ABC', 'RNAM.Race': '00000019'}, True, picked, assets)
    assert asked[:2] == asked[2:]
    old = ('EYES 01000ABC 00000019 00000010', 'EYES 01000ABC 00000019 00000020')
    assert asked[1] == ('EYES 01000ABC 00000019 F', old)
    assert asked[0] == ('EYES 01000ABC 00000019 F TXST', tuple(f'{k} TXST' for k in old))
