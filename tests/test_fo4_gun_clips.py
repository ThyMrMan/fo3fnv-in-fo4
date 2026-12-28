"""FNV gun clips on a vanilla FO4 gun's graph: AnimTextData ids, folder order, annotation timing, the bolt cut, the hold.

See: docs/fork/fo4_spikes.md#spike-4-gun-clips
"""

import collections
import functools
import os
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.clip_retarget import Skeleton, compose, mat_to_quat_wxyz, quat_wxyz_to_mat
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from fo4_import.base.install import FALLOUT4_ESM
from fo4_import.havok.gun_clips import (CLIP_SITE, FNV_GRIP_FINGER, GUN_CLIPS_VERSION, IK_LEFT, ROLE_WEAPON, VIEWS,
                                        Converted, Gun, GunClips, aimed, annotations, bolt_start, centered, crc,
                                        file_id, fnv_stem, is_kept, keep, left_reach, left_targets,
                                        neutral_clip, owned, placed, placeholder, planned, shown, with_folder)
from fo4_import.nif.gun import part_bone, spare_bones
from fo4_import.havok import gun_clips as GC
from fo4_import.havok import kf_cache as KC
from fo4_import.havok.gun_clip_pool import warm
from fo4_import.pipeline import mesh_cache as MC
from fo4_import.pipeline import work_cache as WC
from fo4_import.pipeline.code_tag import ROOT
from fo4_import.pipeline.export_index import Layered, asset_root, export_records
from fo4_import.spike.gun_choice import PROP_KEYWORDS, built_in_scope, properties, traded
from fo4_import.spike.guns import Guns
from record_convert.base.plugin_reader import first_sub, walk
from tests.fo4_versions import check

#: The FNV export the reference guns come from, and those guns: a two-handed bolt rifle and a one-handed pistol.
EXPORT = ROOT / 'export' / 'FalloutNV.esm'
REFERENCE_GUNS = ('WeapNVVarmintRifle', 'WeapNV9mmPistol')
#: A rifle's record fields (anim type 5: class 2hr) for keys over test layers.
RIFLE = {'EditorID': 'WeapX', 'DNAM.FalloutAnimType': '5', 'DNAM.AttackAnim': '68', 'DNAM.ReloadAnim': '12',
         'DNAM.Flags1': '4'}

HUNTING_RIFLE = ['Actors\\Character\\Animations\\Weapon\\HuntingRifle',
                 'Actors\\Character\\Animations\\Weapon\\Rifle\\Neutral',
                 'Actors\\Character\\Animations\\Weapon\\GripRifleStraight',
                 'Actors\\Character\\Animations\\Paired', 'Actors\\Character\\Animations']
LIGHTNING_GUN = ['Actors\\DLC01\\Character\\Animations\\LightningGun',
                 'Actors\\Character\\Animations\\Weapon\\Rifle\\Neutral',
                 'Actors\\Character\\Animations\\Paired', 'Actors\\Character\\Animations']


def test_the_first_person_left_hand_is_read_from_the_posed_clip():
    """Not from the IK target's track; a gun whose hand is vanilla's (a pistol on vanilla's grip) gives none."""
    def frame(at, turn):
        """A row-vector 4x4 at `at` turned `turn` radians about z."""
        return compose(np.array(at, float), quat_wxyz_to_mat((np.cos(turn / 2), 0.0, 0.0, np.sin(turn / 2))))
    vanilla, ours = frame((0, 10, 0), 0.0), frame((1, 12, -2), 0.6)
    names = ['Root', 'Weapon', 'LArm_Hand', IK_LEFT]
    rig = SimpleNamespace(dst=Skeleton(names, [-1, 0, 0, 1], [np.eye(4)] * 4))
    pose = lambda hand: SimpleNamespace(times=np.zeros(1), tracks=[
        BoneTrack(bone=b, rotations=np.array([mat_to_quat_wxyz(m[:3, :3])]), translations=np.array([m[3, :3]]))
        for b, m in (('Weapon', frame((0, 0, 5), 0.3)), ('LArm_Hand', hand), (IK_LEFT, np.eye(4)))])
    placed = ours @ frame((0, 0, 5), 0.3)
    assert np.allclose(left_targets(rig, pose(placed), (vanilla, {}))[1], ours, atol=1e-6), 'read from the pose'
    assert left_targets(rig, pose(vanilla @ frame((0, 0, 5), 0.3)), (vanilla, {})) is None, "vanilla's own grip"
    assert left_targets(rig, pose(placed), None) is None


def test_a_built_in_scope_has_the_scope_flag_and_not_scope_from_mod():
    """The Bozar (Has Scope, iron-sight clips) and the Anti-Materiel Rifle are scoped; the Laser Rifle (scope from
    a mod) and the 9mm are not."""
    assert built_in_scope({'DNAM.Flags1': '6', 'DNAM.Flags2': '1032'})
    assert built_in_scope({'DNAM.Flags1': '68', 'DNAM.Flags2': '8'})
    assert not built_in_scope({'DNAM.Flags1': '68', 'DNAM.Flags2': '8200'})
    assert not built_in_scope({'DNAM.Flags1': '0'})


def test_file_ids_match_vanilla():
    """Ids of files the game ships: the hunting rifle's (Fallout4 - Animations.ba2) and DLC01's lightning gun's."""
    assert crc('|'.join(HUNTING_RIFLE)) == 3461649414
    assert crc('Actors\\Character\\Behaviors\\WeaponBehavior.hkx') == 2796883870
    assert crc('Actors\\Character\\_1stPerson\\Behaviors\\GunBehavior.hkx') == 4210333847
    assert file_id(LIGHTNING_GUN, 'Actors\\Character\\Behaviors\\RightArmInjuredWeaponWrappingBehavior.hkx') \
        == 10448007346973008486


def test_gun_folder_goes_after_paired_folders():
    """The gun's folder is searched first, after the paired-animation folders."""
    first_person = ['Actors\\Character\\_1stPerson\\Animations\\Paired',
                    'Actors\\Character\\_1stPerson\\Animations\\HuntingRifle']
    assert with_folder(first_person, 'X') == [first_person[0], 'X', first_person[1]]
    assert with_folder(HUNTING_RIFLE, 'X')[0] == 'X'


def test_annotations_follow_fnv_keys_else_scale():
    """Vanilla's sounds give way to FNV's own `Sound:` keys (their SOUNs' descriptors); other vanilla events take
    FNV's matching keys, the rest scale with the clip."""
    vanilla = [(0.033, 'SoundPlay.MagOut'), (1.067, 'SoundPlay.MagIn'), (2.0, 'reloadComplete'),
               (2.6, 'EjectShellCasing'), (3.933, 'initiateStart')]
    keys = [(0.0, 'start'), (0.25, 'Sound: Pt1'), (0.55, 'Sound:  Pt2 '), (0.8, 'Eject'), (1.2, 'a:8')]
    assert annotations(vanilla, 4.0, keys, 2.0) == [
        (0.25, 'SoundPlay.FNV_Pt1'), (0.55, 'SoundPlay.FNV_Pt2'), (0.8, 'EjectShellCasing'),
        (1.0, 'reloadComplete'), (3.933 / 2, 'initiateStart')]
    assert annotations(vanilla, 4.0, [(0.8, 'Eject')], 2.0)[0] == (0.8, 'EjectShellCasing'), 'no FNV sound, no sound'


def test_a_part_no_word_maps_rides_a_spare_receiver_bone():
    """FO3's BB carton takes the first spare bone the receiver has; mapped parts and the eye point do not."""
    receiver = {'WeaponBolt': 0, 'WeaponTrigger': 0, 'WeaponExtra1': 0}
    nodes = ['BBGun', '##BBLever', '##BBTrigger', '##BBCarton', '##SightingNode', 'ProjectileNode']
    spares = spare_bones(nodes, receiver)
    assert spares == {'bbcarton': 'WeaponExtra1'}
    assert [part_bone(n, receiver, spares) for n in ('##BBCarton:0', '##BBLever', 'BBGun:0')] == \
        ['WeaponExtra1', 'WeaponBolt', None]
    assert spare_bones(nodes + ['##ZZPart'], receiver) == spares, 'one spare, taken in name order'


def test_a_sighted_clip_puts_the_eye_point_on_the_cameras_axis():
    """A mesh naming no eye point gets its top on its middle; centered moves the gun across (camera x) only, so the
    eye lands on the camera's axis; third person is left alone."""
    gun = Gun(np.eye(4), {}, {})
    gun.surfaces = (([np.array([[0.0, 0.0, 0.0], [5.0, 3.0, 1.0], [2.0, 6.0, -1.0]])]), ())
    gun.add_eye()
    assert gun.eye_made and np.allclose(gun.frames['##SightingNode'][3, :3], (2.0, 6.0, 0.0))
    held = compose(np.array([6.0, -4.5, -20.0]), np.eye(3))
    rig = SimpleNamespace(view=SimpleNamespace(camera=('Camera1st', 'Camera')), fnv_gun=lambda clip, f: [held],
                          camera=lambda moved, f: np.eye(4))
    move = centered(rig, gun, None, None)
    eye = gun.frames['##SightingNode'] @ held @ move
    assert np.isclose(eye[3, 0], 0.0) and np.isclose(eye[3, 1], 6.0 - 4.5) and np.isclose(eye[3, 2], -20.0)
    assert centered(SimpleNamespace(view=SimpleNamespace(camera=None)), gun, None, None) is None


def test_a_hidden_part_scales_to_zero_where_fnvs_clip_hides_it():
    """A part's visibility curve of the clip's length becomes its scale; another length or part gives none."""
    clip = SimpleNamespace(times=np.zeros(3), vis_tracks=[('##BBCarton', np.array([0.0, 1.0, 1.0]))])
    assert shown(clip, '##BBCarton').tolist() == [0.0, 1.0, 1.0]
    assert shown(clip, '##BBLever') is None
    assert shown(SimpleNamespace(times=np.zeros(4), vis_tracks=clip.vis_tracks), '##BBCarton') is None


def test_bolt_starts_the_frame_before_it_moves():
    """The cut falls the frame before the bolt part first moves; no track, no cut."""
    times = np.arange(6) / 30.0
    bolt = np.zeros((6, 3))
    bolt[3:, 0] = 1.0
    clip = DecodedClip(name='a', duration=times[-1], cycle_type=0, frequency=1.0, times=times,
                       tracks=[BoneTrack(bone='##VRBolt', translations=bolt)])
    assert bolt_start(clip, '##VRBolt') == times[2]
    assert bolt_start(clip, '##Other') is None


def test_lever_cut_counts_turns_after_the_shot():
    """A lever that only turns cuts too, never before Hit despite the key's float rounding."""
    times = np.arange(6) / 30.0
    turn = np.tile([1.0, 0.0, 0.0, 0.0], (6, 1))
    turn[3:] = [np.cos(0.1), np.sin(0.1), 0.0, 0.0]
    clip = DecodedClip(name='a', duration=times[-1], cycle_type=0, frequency=1.0, times=times,
                       tracks=[BoneTrack(bone='##BBLever', rotations=turn)], text_keys=[(times[1] - 1e-7, 'Hit')])
    assert bolt_start(clip, '##BBLever') == times[2]
    turn[1:] = turn[3]
    assert bolt_start(clip, '##BBLever') == times[1]


def test_a_missing_sighted_clip_falls_back_to_the_aim_clip(tmp_path):
    """FNV aims with the aim clip where its class lacks iron-sight clips or the gun says not to use them."""
    for name in ('2hlaim.kf', '2haaim.kf', '2haaimis.kf'):
        (tmp_path / name).write_bytes(b'')
    assert fnv_stem(tmp_path, '2hlaimis') == '2hlaim'
    assert fnv_stem(tmp_path, '2haaimis') == '2haaimis'
    assert fnv_stem(tmp_path, '2hlattack3') == '2hlattack3'
    assert fnv_stem(tmp_path, '2haaimis', sights=False) == '2haaim'


def test_left_reach_moves_fnvs_hand_onto_the_gun_to_vanillas_gap():
    """FNV's finger 10 above the gun's nearest vertex moves down to vanilla's 2-unit gap; one already that close
    stays."""
    skeleton = Skeleton(["Weapon", FNV_GRIP_FINGER], [-1, 0], [np.eye(4), np.eye(4)])
    skeleton.local[1][3, :3] = (0.0, 0.0, 10.0)
    skeleton.world = skeleton.fk(skeleton.local)
    clip = DecodedClip(name='aim', duration=0.0, cycle_type=0, frequency=1.0, times=np.zeros(1), tracks=[])
    gun = Gun(np.eye(4), {}, {})
    gun.surfaces = ([np.array([[0.0, 0.0, 0.0], [50.0, 0.0, 0.0]])], [])
    rig = SimpleNamespace(src=skeleton)
    assert np.allclose(left_reach(rig, gun, clip, 2.0), (0.0, 0.0, -8.0))
    assert left_reach(rig, gun, clip, 12.0) is None


def test_a_modular_guns_entry_needs_its_grip_and_its_own_keyword():
    """A laser gun's clips key on the grip mod's AnimsGripPistol plus the receiver's keyword (both from parts), the
    most specific entry it carries wins, the replaced keyword is the gun's own one, never the shared grip's."""
    grip, laser, player = 1, 2, 9

    def entry(targets, view, actor=()):
        return {'target': list(targets), 'actor': list(actor), 'flags': struct.pack('<HH', ROLE_WEAPON, view)}

    pair, shared, player_pair = entry((grip, laser), 1), entry((grip,), 1), entry((grip, laser), 1, (player,))
    owner = SimpleNamespace(entries=[shared, pair, player_pair, entry((grip, laser, 7), 1)], player=player)
    found = GunClips.template_entries(owner, [laser, grip], {grip, laser})
    assert found == {1: (pair, player_pair, laser)}
    assert GunClips.template_entries(owner, [laser], set()) == {}


def test_a_gun_trading_two_keywords_trades_both_in_every_entry():
    """aimed() trades each view's keyword, so an entry targeting both asks for nothing the gun gave up."""
    grip, rifle, barrel = 1, 2, 3
    trades = {barrel: placeholder(barrel), rifle: placeholder(rifle)}
    entries = [{'target': [barrel, rifle]}, {'target': [grip, rifle]}, {'target': [grip]}]
    carried = {trades.get(k, k) for k in (grip, rifle, barrel)}
    made = [aimed(e, trades) for e in entries]
    assert all(set(e['target']) <= carried for e in made)
    assert made[1]['target'] == [grip, placeholder(rifle)] and entries[0]['target'] == [barrel, rifle]


def test_traded_swaps_only_the_replaced_keyword_properties():
    """An OMOD's keyword properties take the gun's own keyword; other properties and keywords are kept."""
    props = [(4, 2, PROP_KEYWORDS, 100), (4, 2, PROP_KEYWORDS, 200), (2, 0, 25, 100)]
    data = bytes(4) + struct.pack('<I', len(props)) + bytes(8) + b''.join(
        struct.pack('<B3xB3xH2xI4x4x', t, f, p, v) for t, f, p, v in props)
    swapped = [struct.unpack('<I', v)[0] for _, _, _, v in properties(traded(data, {100: 555}))]
    assert swapped == [555, 200, 100]


def test_a_neutral_layer_holds_every_bone_at_identity_for_the_layers_length():
    """An additive layer's stand-in moves nothing: identity rotation, no translation, over the vanilla length."""
    clip = neutral_clip(['RArm_Hand', 'LArm_Hand'], 0.333)
    assert clip.duration == 0.333 and list(clip.times) == [0.0, 0.333]
    assert [t.bone for t in clip.tracks] == ['RArm_Hand', 'LArm_Hand']
    for t in clip.tracks:
        assert np.allclose(t.rotations, (1.0, 0.0, 0.0, 0.0)) and np.allclose(t.translations, 0.0)


def _fists(monkeypatch, fnv: tuple, fo4: tuple) -> SimpleNamespace:
    """A rig whose right fingers are at `fnv` on FNV's gun and at `fo4` on FO4's, the thumb far off."""
    monkeypatch.setattr(GC, 'gun_clip', lambda kf: None)
    monkeypatch.setattr(GC, 'fnv_finger', lambda rig, gun, clip, bone: np.array(fnv, float))
    monkeypatch.setattr(GC, 'vanilla_finger', lambda anim, rig, bone: np.array((99.0, 0, 0) if bone.endswith('11') else fo4))
    return SimpleNamespace(src=SimpleNamespace(names=['Bip01 R Finger1', 'Bip01 R Hand']),
                           dst=SimpleNamespace(names=['RArm_Finger11', 'RArm_Finger21']))


def test_a_heavy_guns_handle_is_put_in_the_right_fist(tmp_path, monkeypatch):
    """The gun moves, in the hand's frame, by FO4's fist less FNV's; without FNV's aim clip it stays."""
    rig, aim = _fists(monkeypatch, (1.0, 2.0, 3.0), (1.0, 5.0, 3.0)), tmp_path / '2hhaim.kf'
    held = np.eye(4)
    held[:3, :3] = [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]
    assert GC.in_hand(rig, None, 'anim', held, aim) is held
    aim.write_bytes(b'kf')
    assert np.allclose(GC.in_hand(rig, None, 'anim', held, aim)[3, :3], (-3.0, 0.0, 0.0))


def test_a_heavy_guns_relaxed_clips_are_its_aim_on_fo4s_legs(tmp_path):
    """Third person only, and only the heavy class."""
    names = {'attack': 'attackright', 'letter': 'a', 'auto': True, 'sights': True}
    relaxed = lambda cls, view: ('posea_idle1', cls + 'aim', 'stride') in planned(tmp_path, cls, names, view)
    assert relaxed('2hh', 0) and not relaxed('2hh', 1) and not relaxed('2ha', 0)
    assert ('WPNFireAutoReady', '2haattackloop', 'loop') in planned(tmp_path, '2ha', names, 0)


def test_a_clip_moving_no_weapon_bone_holds_it_where_its_class_equips_it(tmp_path, monkeypatch):
    """2hhaim and sneak2hhaim take the equip clip's last Weapon frame for every frame; a clip's own track stays."""
    equip, own = np.array([[0.0, 0, 0], [6.0, 2, 3]]), np.ones((2, 3))
    tracks = {'2hhequip': [BoneTrack('Weapon', equip, np.zeros((2, 4)))], '2hhaim': [], 'sneak2hhaim': [],
              '2hhattackloop': [BoneTrack('Weapon', own, np.zeros((2, 4)))]}
    monkeypatch.setattr(KC, 'decoded_clip', lambda path: (DecodedClip(
        'c', 1.0, 0, 1.0, times=np.zeros(2 if 'equip' in path else 3), tracks=list(tracks[Path(path).stem])), None))
    for stem in tracks:
        (tmp_path / f'{stem}.kf').write_bytes(b'kf')
    for stem in ('2hhaim', 'sneak2hhaim'):
        track, = KC.gun_clip(tmp_path / f'{stem}.kf').tracks
        assert track.bone == 'Weapon' and np.allclose(track.translations, [(6, 2, 3)] * 3)
    assert KC.gun_clip(tmp_path / '2hhattackloop.kf').tracks[0].translations is own
    (tmp_path / 'dlc').mkdir()
    (tmp_path / 'dlc' / '2hhaim.kf').write_bytes(b'')
    dlc, = KC.gun_clip(Layered((tmp_path / 'dlc', tmp_path)) / '2hhaim.kf').tracks
    assert dlc.bone == KC.WEAPON_BONE
    assert not KC.gun_clip(tmp_path / '2hhaim.kf').tracks[0].rotations.any()


def test_a_kf_is_decoded_once_and_each_caller_gets_its_own_copy(tmp_path, monkeypatch):
    """decoded() decodes a .kf once per content: again this run from memory, a later run from the work cache;
    changing what it returned changes no later copy."""
    calls = []
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    monkeypatch.setattr(KC, 'decode_kf', lambda path, fps: calls.append(path) or [
        DecodedClip('idle', 1.0, 0, 1.0, times=np.zeros(2), tracks=[BoneTrack('Bip01', np.zeros((2, 3)))])])
    kf = tmp_path / 'idle.kf'
    kf.write_bytes(b'kf')
    first = KC.decoded(kf)
    first[0].tracks[0].translations += 5.0
    KC._pickled.cache_clear()
    again, (clip, _) = KC.decoded(kf), KC.decoded_clip(kf, extract_motion=False)
    assert len(calls) == 1 and not again[0].tracks[0].translations.any() and clip.name == 'idle'


def _layer(root, files: dict):
    """Export layer `root` holding {path under the first-person clip folder: bytes}; `root`."""
    for name, data in files.items():
        path = root / 'meshes' / VIEWS[0].fnv.replace('\\', '/') / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root


def _rifle_key(tmp_path, *layers) -> tuple:
    """GunClips.key of RIFLE over export `layers` (first searched first)."""
    clips = GunClips.__new__(GunClips)
    clips.export_meshes = Layered(layers, 'meshes')
    gun_path = tmp_path / 'gun.nif'
    gun_path.write_bytes(b'gun')
    return clips.key(RIFLE, ([1, 2], {3}), gun_path, {'Weapon': np.eye(4)}, np.eye(4), ((), ()))


def test_a_master_holding_none_of_a_guns_files_leaves_its_key(tmp_path):
    """A gun's key follows each file it reads to the layer holding it: a master with other clips leaves it; a
    master replacing its aim clip, or adding the sighted aim its class lacked, changes it."""
    game = _layer(tmp_path / 'game', {'skeleton.nif': b'skeleton', '2hraim.kf': b'aim', '2hrequip.kf': b'equip'})
    key = _rifle_key(tmp_path, game)
    unrelated = _layer(tmp_path / 'unrelated', {'1hpaim.kf': b'pistol', 'locomotion/2hrrun.kf': b'run'})
    assert _rifle_key(tmp_path, unrelated, game) == key
    assert _rifle_key(tmp_path, _layer(tmp_path / 'aim', {'2hraim.kf': b'other aim'}), game) != key
    assert _rifle_key(tmp_path, _layer(tmp_path / 'sighted', {'2hraimis.kf': b'sights'}), game) != key


def test_a_kept_gun_holds_placeholders_and_one_copy_of_each_file(tmp_path, monkeypatch):
    """keep() stores each written file once by its bytes; the entry's own-keyword placeholders take any plugin's
    FormIDs (owned); placed() writes the files, needing no cached copy of one already in place; a file gone from
    both makes the entry a miss."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    entry = {'target': [7, placeholder(5)], 'actor': [], 'paths': [], 'flags': bytes(4)}
    made, data = Converted({5: placeholder(5)}, None, {}), tmp_path / 'data'
    keep(('a',), (made, [entry], {'x/a.hkx': b'clip', 'x/b.hkx': b'clip'}))
    keep(('b',), (made, [], {'y/a.hkx': b'clip'}))
    assert len(list((tmp_path / 'work' / 'gun_clip_files').rglob('*.ran'))) == 1 and is_kept(('a',))
    found = placed(('a',), data)
    assert [(data / rel).read_bytes() for rel in ('x/a.hkx', 'x/b.hkx')] == [b'clip', b'clip']
    assert owned(found[1][0], {5: 0x0300ABCD})['target'] == [7, 0x0300ABCD]
    for blob in (tmp_path / 'work' / 'gun_clip_files').rglob('*'):
        if blob.is_file():
            blob.unlink()
    assert placed(('a',), data) is not None and is_kept(('a',))
    (data / 'x' / 'b.hkx').write_bytes(b'changed')
    assert placed(('a',), data) is None


def test_placed_trusts_a_matching_stamp_and_hashes_a_moved_file(tmp_path, monkeypatch):
    """A clip file whose size and time match its stamp is taken as holding its digest (not read) and touched, its
    stamp updated; once its time moves, its bytes decide."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    data, stamps, target = tmp_path / 'data', {}, tmp_path / 'data' / 'x' / 'a.hkx'
    keep(('a',), (None, [], {'x/a.hkx': b'clip'}))
    assert placed(('a',), data, stamps) is not None and list(stamps) == [str(target)]
    when = target.stat().st_mtime_ns - 10 ** 9
    target.write_bytes(b'CLIP')
    os.utime(target, ns=(when, when))
    stamps[str(target)][1] = when
    assert placed(('a',), data, stamps) is not None and target.read_bytes() == b'CLIP'
    assert stamps[str(target)][1] == target.stat().st_mtime_ns != when
    os.utime(target, ns=(when, when))
    assert placed(('a',), data, stamps) is not None and target.read_bytes() == b'clip'


def test_the_pool_starts_only_for_guns_not_kept(tmp_path, monkeypatch):
    """warm() makes nothing, and starts no worker, when every job's clips are kept."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    keep(('kept',), (None, [], {}))
    assert warm([(('kept',), None)], tmp_path) == 0


def _reference_gun(guns: Guns, clips: GunClips, rec: dict) -> tuple:
    """(GunClips.key, maker of GunClips.recorded) of FNV gun `rec`, chosen and built as a build does."""
    choice, subs, mesh = guns.choose(rec)
    receiver, matrix, made = guns.built(choice, mesh)
    args = guns.clip_args(rec, (subs, choice.includes), mesh[1], receiver, (made, matrix))
    return clips.key(*args), functools.partial(clips.recorded, args)


@pytest.mark.skipif(not (EXPORT / 'WEAP.txt').is_file() or not FALLOUT4_ESM.is_file(),
                    reason='needs the FNV export and Fallout 4')
def test_gun_clips_version_is_honest(tmp_path, monkeypatch):
    """REFERENCE_GUNS' clips made cold (work and mesh caches under tmp_path) match their digests recorded under
    GUN_CLIPS_VERSION (tests/fo4_versions.py)."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    monkeypatch.setattr(MC, 'CACHE', tmp_path / 'meshes')
    fo4 = FALLOUT4_ESM.read_bytes()
    keywords = {(first_sub(r.body, b'EDID') or b'').rstrip(b'\0').decode(): r.form_id for r, _ in walk(fo4, b'KYWD')}
    builder = SimpleNamespace(fo4=fo4, keywords=keywords, export_dir=EXPORT, data_dir=tmp_path / 'data',
                              counts=collections.Counter())
    guns, clips = Guns(builder, {}), GunClips(fo4, asset_root(EXPORT, 'meshes'), tmp_path / 'data')
    recs = {r['EditorID']: r for r in export_records(EXPORT, 'WEAP') if r['EditorID'] in REFERENCE_GUNS}
    check(CLIP_SITE, GUN_CLIPS_VERSION, {edid: _reference_gun(guns, clips, recs[edid]) for edid in REFERENCE_GUNS})
