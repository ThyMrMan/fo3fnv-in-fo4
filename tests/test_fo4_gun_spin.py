"""FNV's spin attacks on FO4's charge and fire clips, and the barrel on the bone FO4's hangs on."""

import struct
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok import gun_spin as S
from fo4_import.havok.gun_clips import BOLT, annotations, cut_piece, planned
from fo4_import.nif.gun import BARREL_POINT, barrel_bone, part_bone, receiver_bones, spare_bones

#: A spin clip's text keys: up for a second, two seconds of firing, down for one.
KEYS = [(0.0, 'start'), (1.0, 'Fire'), (3.0, 'Loop'), (4.0, 'end')]


def _clip(keys=KEYS) -> DecodedClip:
    """Four seconds at ten samples a second, a track telling the sample."""
    times = np.arange(41) / 10
    at = np.stack([np.arange(41.0), np.zeros(41), np.zeros(41)], axis=1)
    return DecodedClip(name='spin', duration=4.0, cycle_type=0, frequency=1.0, times=times,
                       tracks=[BoneTrack(bone='##Barrel', rotations=None, translations=at)], text_keys=list(keys))


def _samples(clip) -> list:
    """The source samples a cut of _clip() plays."""
    return clip.tracks[0].translations[:, 0].astype(int).tolist()


def test_a_spin_clips_parts_are_cut_at_its_keys():
    """Up to Fire; Fire to Loop again and again; from Loop, held to vanilla's length; nothing without the keys."""
    assert _samples(cut_piece(_clip(), S.UP, 1.0, None)) == list(range(11))
    down = _samples(cut_piece(_clip(), S.DOWN, 2.0, None))
    assert down == list(range(30, 41)) + [40] * 10
    assert _samples(cut_piece(_clip(), 'loop', 4.0, None)) == list(range(10, 30)) * 2 + [10]
    plain = _clip([(0.0, 'start'), (4.0, 'end')])
    assert cut_piece(plain, S.UP, 1.0, None) is None and cut_piece(plain, S.DOWN, 1.0, None) is None
    assert _samples(cut_piece(plain, 'loop', 1.0, None)) == list(range(11))


def test_a_spin_attack_takes_the_charge_and_fire_clips_where_its_file_is(tmp_path):
    """2hhattackspin for automatic fire and both charges; a class without the clip, or another attack, keeps its own."""
    (tmp_path / '2hhattackspin.kf').write_bytes(b'')
    names = {'attack': 'attackspin', 'letter': 'e', 'sights': False}
    rows = {name: (stem, piece) for name, stem, piece in planned(tmp_path, '2hh', names, 1)}
    assert rows['WPNFireAutoReadyForward'] == rows['WPNFireAutoSighted'] == ('2hhattackspin', 'loop')
    assert [rows[name] for name, _ in S.CHARGES] == [('2hhattackspin', piece) for _, piece in S.CHARGES]
    third = {name: (stem, piece) for name, stem, piece in planned(tmp_path, '2hh', names, 0)}
    assert third['WPNFireAutoReadySlave'] == ('2hhattackspin', 'loop') and third['WPNChargeUp'] == ('2hhattackspin', S.UP)
    assert third['sneakWPNFireAutoReady'] == ('sneak2hhattackloop', 'loop'), 'no sneaking spin here'
    other = planned(tmp_path, '2hl', names, 1)
    assert ('WPNFireAutoSighted', '2hlattackloop', 'loop') in other and ('WPNChargeUp', '2hlaim', 'still') in other
    assert ('WPNFireAutoSighted', '2hhattackloop', 'loop') in planned(tmp_path, '2hh', {**names, 'attack': 'attackleft'}, 1)


def test_a_held_clip_keeps_vanillas_sounds_when_asked():
    """The spin-up's sound is vanilla's: FNV's clip names none."""
    vanilla = [(0.0, 'SoundPlay.SpinUp'), (0.5, 'weaponFire')]
    assert annotations(vanilla, 1.0, [], 2.0, True) == [(0.0, 'SoundPlay.SpinUp'), (1.0, 'weaponFire')]
    assert annotations(vanilla, 1.0, [], 2.0) == [(1.0, 'weaponFire')]


def _receiver(parent: str) -> SimpleNamespace:
    """A NIF whose P-Barrel hangs on node `parent`."""
    names = b''.join(struct.pack('<I', len(n)) + n for n in (parent.encode(), b'P-Barrel'))
    return SimpleNamespace(blocks=[('BSConnectPoint::Parents', struct.pack('<II', 0, 1) + names + struct.pack('<8f', 1, *[0] * 7))])


def test_a_barrel_rides_the_weapon_bone_the_receivers_hangs_on():
    """P-Barrel on WeaponBolt moves FNV's barrel there, unless a bolt has it; on the body it moves nothing."""
    assert barrel_bone(_receiver(BOLT)) == {BARREL_POINT: BOLT} and barrel_bone(_receiver('FlamerReceiver')) == {}
    bones, nodes = {BOLT: 0, BARREL_POINT: BOLT, 'WeaponExtra1': 0}, ['##MinigunAmmo', '##MinigunBarrel', '##MinigunGun']
    spares = spare_bones(nodes, bones)
    assert spares == {'minigunbarrel': BOLT, 'minigunammo': 'WeaponExtra1'}
    assert part_bone('##MinigunBarrel:1', bones, spares) == BOLT
    assert 'minigunbarrel' not in spare_bones(nodes + ['##Bolt'], {BOLT: 0, BARREL_POINT: BOLT})
    assert spare_bones(nodes, {BOLT: 0}) == {}


@pytest.mark.skipif(not (FALLOUT4_DIR / 'Data').is_dir(), reason='needs Fallout 4')
def test_fo4s_minigun_hangs_its_barrel_on_its_bolt_bone():
    """The Minigun's receiver names WeaponBolt, the Flamer's none; the point is no bone's frame."""
    read = Archives(FALLOUT4_DIR / 'Data').read
    minigun = receiver_bones(read('meshes\\weapons\\minigun\\minigun.nif'))
    assert minigun[BARREL_POINT] == BOLT and minigun[BOLT].shape == (4, 4)
    assert BARREL_POINT not in receiver_bones(read('meshes\\weapons\\flamer\\flamer.nif'))
