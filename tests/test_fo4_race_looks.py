"""The hair and eyes FNV draws a person in: its own only where its race allows them, else its race's, else none.

See: docs/fork/fo4_spikes.md#race-looks
"""

import collections
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import.base.install import FALLOUT4_ESM
from fo4_import.face import facegeom
from fo4_import.spike import face_fits, fnv_npc
from fo4_import.spike import own_heads as OH
from fo4_import.spike.head_parts import HeadChoice
from record_convert.base.plugin_reader import subrecords

#: An export's records: hairs for both sexes (DATA 1), for women (3: not male) and for men (5: not female).
HELD = {
    'HAIR': [{'FormID': 'ANY', 'DATA.Flags': '1'}, {'FormID': 'HERS', 'DATA.Flags': '3'},
             {'FormID': 'HIS', 'DATA.Flags': '5'}, {'FormID': 'OTHER', 'DATA.Flags': '1'}],
    'EYES': [{'FormID': 'BLUE', 'ICON': 'a.dds'}, {'FormID': 'GREEN', 'ICON': 'b.dds'},
             {'FormID': 'PLAIN', 'ICON': 'Characters\\Eyes\\EyeDefault.dds'}],
    'RACE': [{'FormID': 'R', 'HairCount': '3', 'Hair[0]': 'ANY', 'Hair[1]': 'HERS', 'Hair[2]': 'HIS',
              'DNAM.MaleHair': 'HIS', 'DNAM.FemaleHair': 'HERS', 'EyesCount': '2', 'Eyes[0]': 'GREEN', 'Eyes[1]': 'BLUE'},
             {'FormID': 'BARE', 'DNAM.MaleHair': '00000000', 'DNAM.FemaleHair': '00000000'}],
}


@pytest.fixture
def held(monkeypatch, tmp_path):
    """An export folder holding HELD."""
    monkeypatch.setattr(fnv_npc, 'export_records', lambda export_dir, kind: HELD[kind])
    return tmp_path


def _looks(export: Path, race: str, female: bool, **own) -> tuple:
    """(hair, eyes) as_drawn gives a person of `race` with its `own` hair and eyes."""
    npc = {'RNAM.Race': race, 'ACBS.Flags': str(int(female)),
           **{{'hair': 'HNAM.Hair', 'eyes': 'ENAM.Eyes'}[k]: v for k, v in own.items()}}
    drawn = fnv_npc.as_drawn(export, npc)
    assert fnv_npc.as_drawn(export, drawn) == drawn
    return drawn.get('HNAM.Hair'), drawn.get('ENAM.Eyes')


def test_own_hair_and_eyes_stay_where_the_race_allows_them(held):
    """A listed hair for the sex, and any eyes, are the person's own."""
    assert _looks(held, 'R', False, hair='ANY', eyes='BLUE') == ('ANY', 'BLUE')
    assert _looks(held, 'R', True, hair='ANY', eyes='PLAIN') == ('ANY', 'PLAIN')


@pytest.mark.parametrize('own', [{}, {'hair': 'OTHER'}, {'hair': 'GONE'}])
def test_no_hair_or_one_the_race_lacks_gives_the_races(held, own):
    """The race's default for the sex, and its first eyes."""
    assert _looks(held, 'R', False, **own) == ('HIS', 'GREEN')
    assert _looks(held, 'R', True, **own) == ('HERS', 'GREEN')


def test_hair_of_the_other_sex_gives_the_races(held):
    """A man in hair flagged not male, a woman in hair flagged not female."""
    assert _looks(held, 'R', False, hair='HERS')[0] == 'HIS'
    assert _looks(held, 'R', True, hair='HIS')[0] == 'HERS'


def test_a_race_with_no_hair_leaves_its_people_bald(held):
    """No default hair: bald, whatever the record names; no eyes listed: EyeDefault's."""
    assert _looks(held, 'BARE', False) == (None, 'PLAIN')
    assert _looks(held, 'BARE', True, hair='ANY') == (None, 'PLAIN')


def test_a_face_fits_key_follows_the_races_hair(held, monkeypatch):
    """A person with no hair shares its key with one naming the race's hair and eyes, not with a race of none."""
    monkeypatch.setattr(face_fits, 'basis_hash', lambda female: 'basis')
    monkeypatch.setattr(face_fits, 'head_parts', lambda export_dir, form_id: [])
    key = lambda **own: face_fits.fit_key(held, {'FormID': '1', 'ACBS.Flags': '0', 'RNAM.Race': 'R', **own}, False)
    assert key() == key(**{'HNAM.Hair': 'HIS', 'ENAM.Eyes': 'GREEN'}) != key(**{'HNAM.Hair': 'ANY'})


@pytest.mark.skipif(not FALLOUT4_ESM.exists(), reason='needs Fallout4.esm')
def test_bald_people_share_one_hair_part_with_no_mesh(held, monkeypatch):
    """Two bald people wear one HDPT: hair, both sexes, no model, race list or vanilla name; FaceGen then draws
    neither it nor the race's default hair."""
    monkeypatch.setattr(OH.fnv_npc, 'worn_parts', lambda export_dir, form_id: [])
    added = []
    writer = SimpleNamespace(derive_formid=lambda site, key, legacy=(): 0x800, add_record=lambda sig, raw: added.append(raw))
    heads = OH.OwnHeads(SimpleNamespace(writer=writer, fo4=FALLOUT4_ESM.read_bytes(), counts=collections.Counter()), held)
    heads.own = {kind: set() for kind in OH.OWN_TYPES}
    worn = [heads.of({'FormID': '1', 'RNAM.Race': 'BARE'}, female, HeadChoice(), None, None)[1] for female in (False, True)]
    assert worn == [[0x800], [0x800]] and len(added) == 1
    subs = list(subrecords(added[0][24:]))
    assert dict(subs) == {b'EDID': b'FNV_NoHair\0', b'DATA': bytes([6]), b'PNAM': struct.pack('<I', 3)}
    bald, default = facegeom.Rec('', b'HDPT', subs), facegeom.Rec('', b'HDPT', subs + [(b'MODL', b'hair.nif\0')])
    monkeypatch.setattr(facegeom, '_by_sex', lambda race, female, tag: ['default'])
    src = SimpleNamespace(get=lambda rec, data: default if data == 'default' else bald)
    person = facegeom.Rec('', b'NPC_', [(b'PNAM', struct.pack('<I', 0x800))])
    assert facegeom.head_parts(src, person, None, False) == []
