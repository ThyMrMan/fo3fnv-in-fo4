"""Worn clothes and headgear in an asset overlay: the paths a build ships them at, and what is written there.

See: docs/fork/fo4_plugin_layout.md#worn-replacers
"""

from types import SimpleNamespace

import pytest

from fo4_import.pipeline import overlay as OV
from fo4_import.pipeline import overlay_worn as W

SHIPS = {f'meshes/fnv/{name}' for name in (
    'a/hat.nif', 'a/hat_worn_30_46.nif', 'a/hat_worn_30_46_female.nif', 'a/hat_worn_30_46_child.nif',
    'a/suit.nif', 'a/suit_1stperson.nif', 'a/suit_female.nif', 'a/suit_female_1stperson.nif',
    'a/ghoul_whole.nif', 'a/ghoul_whole_1stperson.nif', 'a/rock.nif', 'a/suit_go.nif')}


def test_every_worn_path_is_found_by_its_model():
    """Headgear by sex and slots, an outfit in both views, one with its own hands; other meshes are not worn."""
    found = W.worn_pieces(SHIPS)
    assert set(found) == {'a/hat.nif', 'a/suit.nif', 'a/ghoul.nif'}
    assert {(p.sex, p.slots) for p in found['a/hat.nif']} == {(sex, (30, 46)) for sex in ('male', 'female', 'child')}
    assert {(p.name, p.sex, p.first) for p in found['a/suit.nif']} == {
        ('fnv/a/suit.nif', 'male', False), ('fnv/a/suit_1stperson.nif', 'male', True),
        ('fnv/a/suit_female.nif', 'female', False), ('fnv/a/suit_female_1stperson.nif', 'female', True)}
    assert {p.name for p in found['a/ghoul.nif'] if p.own_hands} == {'fnv/a/ghoul_whole.nif',
                                                                    'fnv/a/ghoul_whole_1stperson.nif'}


def test_a_model_shipped_only_as_worn_is_wanted_from_a_pack():
    """A pack's archive is asked for it though its plain mesh is not shipped."""
    assert 'meshes/a/ghoul.nif' in OV.replaceable(SHIPS)


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """OV.meshes() of a pack's rock, hat, suit and ghoul with converting and fitting faked: the ghoul rigid."""
    fitter = SimpleNamespace(
        export_dir=tmp_path, rigid=lambda rel: 'ghoul' in rel, on_head=lambda rel, sex: (True, None),
        static=lambda rel: SimpleNamespace(nif=b'static'), path=lambda rel: tmp_path / rel,
        worn_head=lambda rel, sex, slots: f'head {sex} {slots}'.encode(),
        worn_body=lambda nif, path, sex, first, own: f'body {sex} {first}'.encode())
    monkeypatch.setattr(W, 'fitter', lambda export_dir, plugin: fitter)
    monkeypatch.setattr(W, 'stage_files', lambda *_: None)
    monkeypatch.setattr(OV, 'warm', lambda *_: None)
    monkeypatch.setattr(OV, 'write_assets', lambda export_dir, rel, data_dir, **how: (f'fnv/{rel}', None))
    rels = {f'a/{name}.nif' for name in ('rock', 'hat', 'suit', 'ghoul', 'unshipped')}
    return tmp_path / 'out', OV.meshes(tmp_path, tmp_path / 'out', tmp_path / 'x.esm', SHIPS, rels, 1)


def test_an_outfits_own_path_gets_the_fitted_mesh_not_the_static(fake):
    """The suit's plain path is not among the statics finish() writes, and holds the man's third person body."""
    out, (statics, worn) = fake
    assert {p.name for p in statics} == {'rock.nif', 'hat.nif'} and worn == 7
    assert (out / 'Meshes/fnv/a/suit.nif').read_bytes() == b'body male False'
    assert (out / 'Meshes/fnv/a/suit_female_1stperson.nif').read_bytes() == b'body female True'
    assert (out / 'Meshes/fnv/a/hat_worn_30_46_child.nif').read_bytes() == b'head child (30, 46)'


def test_an_outfit_with_no_bones_is_left_out_and_said(fake, capsys, tmp_path):
    """Nothing is written for it, and the log names it."""
    out, _ = fake
    assert not list(out.rglob('ghoul*'))
    OV.meshes(tmp_path, out, tmp_path / 'x.esm', SHIPS, {'a/ghoul.nif'}, 1)
    assert 'left out, an outfit with no bones: meshes/a/ghoul.nif' in capsys.readouterr().out
