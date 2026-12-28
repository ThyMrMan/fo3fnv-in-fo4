"""Melee and unarmed clip specs, class selection, injured-folder ordering, bare unarmed, and super mutant mapping."""

import collections
import struct
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from external.pynifly_hkx.anim_fo4 import AnimationData, TrackData, write_fo4_animation
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok import melee_clips as MC
from fo4_import.havok.anim_offsets import motion
from fo4_import.havok.gun_clips import GunClips
from fo4_import.havok.melee_clips import (ANIMS, SPEC_1HM, SPEC_2HM, SPEC_H2H, SPEC_H2H_3, SPEC_H2H_5, insert_folders,
                                          over_aim, planned_names, traded)
from fo4_import.rig.assets import patch_motion, travel_as
from fo4_import.spike.melee_anims import KEYWORD_SITE, UNARMED_HUMAN, MeleeAnims, spec_of, swings
from fo4_import.spike.mutant_subgraphs import keyword_classes
from record_convert.base.plugin_reader import first_sub, walk
from record_convert.base.writer import pack_subrecord


def _rec(anim_type: int, attack_anim: int = 255) -> dict:
    """Minimal FNV WEAP dict with FalloutAnimType and AttackAnim."""
    return {'DNAM.FalloutAnimType': anim_type, 'DNAM.AttackAnim': attack_anim}


def _plugin(records: list) -> bytes:
    """Pack a tiny Fallout4.esm-shaped plugin holding `records` grouped by signature."""
    by_sig = collections.defaultdict(list)
    for sig, raw in records:
        by_sig[sig].append(raw)
    body = b''.join(struct.pack('<4sI4sI8x', b'GRUP', 24 + sum(len(r) for r in rs), sig.encode(), 0) + b''.join(rs)
                    for sig, rs in by_sig.items())
    return pack_fo4_record('TES4', 0, 0, b'') + body


def test_spec_of_maps_every_melee_and_unarmed_class_and_excludes_rippers():
    """1HM default swings, 2HM including Chainsaw/Thermic Lance, H2H default/gauntlet/power-fist, Rippers excluded."""
    assert spec_of(_rec(1, 255)) is SPEC_1HM
    assert spec_of(_rec(1, 26)) is SPEC_1HM
    assert spec_of(_rec(1, 80)) is None and not swings(_rec(1, 80))
    assert spec_of(_rec(2, 255)) is SPEC_2HM
    assert spec_of(_rec(2, 80)) is SPEC_2HM
    assert spec_of(_rec(2, 86)) is SPEC_2HM
    assert spec_of(_rec(0, 255)) is SPEC_H2H
    assert spec_of(_rec(0, 38)) is SPEC_H2H_3
    assert spec_of(_rec(0, 50)) is SPEC_H2H_5
    assert spec_of(_rec(5, 255)) is None


def test_insert_folders_keeps_injured_folders_ahead_of_fnv_folders():
    """Plain entries put FNV folders first; injured entries keep Injured folders ahead so crippled arms stay intact."""
    plain = ['Actors\\Character\\Animations\\1HM', 'Actors\\Character\\Animations\\Paired']
    assert insert_folders(plain, ['Actors\\FNV\\Character\\Animations\\1HM'])[0].endswith('\\1HM')
    injured = ['Actors\\Character\\Animations\\1HM\\Injured\\Left', 'Actors\\Character\\Animations\\1HM']
    out = insert_folders(injured, ['Actors\\FNV\\Character\\Animations\\1HM'])
    assert out == ['Actors\\Character\\Animations\\1HM\\Injured\\Left', 'Actors\\FNV\\Character\\Animations\\1HM',
                   'Actors\\Character\\Animations\\1HM']


def test_planned_names_cover_both_views_and_inherit_base_h2h_clips():
    """1HM/2HM/H2H map both views; H2H_3 and H2H_5 override attacks while inheriting base H2H clips."""
    for spec in (SPEC_1HM, SPEC_2HM, SPEC_H2H):
        third, first = planned_names(spec, 0), planned_names(spec, 1)
        assert {'idle', 'sneakidle', 'equip', 'unequip', 'block', 'recoilright', 'attackstandinga',
                'attackstandingpower', 'walkforward', 'walkforwardrelaxed'} <= set(third)
        assert {'idle', 'equip', 'unequip', 'block', 'recoilright', 'attacka', 'attackb',
                'attackpowerstanding', 'runforward'} <= set(first)
    assert planned_names(SPEC_H2H, 0)['killmovestomp'] == 'h2hstomp'
    assert planned_names(SPEC_H2H, 0)['attack180behind'] == 'h2hattackcustom1power'
    assert planned_names(SPEC_H2H, 0)['attackparalyzingpalm'] == 'h2hattackcustom2power'
    assert planned_names(SPEC_H2H, 0)['teleportationland'] == 'h2hattackcustom4power'
    assert planned_names(SPEC_H2H, 0)['teleportationland2'] == 'h2hattackcustom5power'
    assert planned_names(SPEC_H2H, 0)['teleportationland3'] == 'h2hcounter'
    assert planned_names(SPEC_H2H, 1)['attackonrecoil'] == 'h2hattackcustom1power'
    assert planned_names(SPEC_H2H, 1)['attackripper'] == 'h2hattackcustom2power'
    assert planned_names(SPEC_H2H, 1)['attackripperstart'] == 'h2hattackcustom4power'
    assert planned_names(SPEC_H2H, 1)['attackripperstop'] == 'h2hattackcustom5power'
    assert planned_names(SPEC_H2H, 1)['attackblockbash'] == 'h2hcounter'
    h3_third, h5_first = planned_names(SPEC_H2H_3, 0), planned_names(SPEC_H2H_5, 1)
    assert h3_third['attackstandinga'] == 'h2hattack3_a' and h3_third['idle'] == 'h2haim'
    assert h5_first['attacka'] == 'h2hattack5_a' and h5_first['block'] == 'mtblockidle'


def test_mutant_subgraphs_maps_traded_2hm_and_unarmed_keywords():
    """FNV_Anims2hmWeapon maps to Anims2hmWideWeapon and FNV_AnimsUnarmed maps to AnimsUnarmed on SuperMutantRace."""
    kws = {'Anims2hmWeapon': 0xA7C45, 'Anims2hmWideWeapon': 0xEB4A2, 'AnimsUnarmed': 0x2405E}
    replaced = {0x01000801: 0xA7C45, 0x01000802: 0x2405E}
    mapped = keyword_classes(replaced, kws, vanilla=False)
    assert mapped[0x01000801] == 0xEB4A2
    assert mapped[0x01000802] == 0x2405E


def _exports(folder) -> tuple:
    """A game's export folder, holding the player's record, and that of a mod without masters or people."""
    game, mod = folder / 'FalloutNV.esm', folder / 'The Mod Configuration Menu'
    game.mkdir(), mod.mkdir()
    (game / 'NPC_.txt').write_text('---RECORD_BEGIN---\nSignature=NPC_\nFormID=00000007\nEditorID=Player\n'
                                   '---RECORD_END---\n', encoding='utf-8')
    return game, mod


def test_melee_anims_keeps_1hm_formid_key_and_overrides_bare_unarmed_only_on_base_builds(tmp_path):
    """1HM keeps its derive_formid key; a game's build overrides UnarmedHuman (0xC2C27), a DLC's and a mod's without
    masters do not; a template without the class's keyword (a sledge on Anims2hmWideWeapon) makes no record."""
    game, mod = _exports(tmp_path)
    kws = {ANIMS: 0x23465, 'Anims2hmWeapon': 0xA7C45, 'AnimsUnarmed': 0x2405E}
    kywd_recs = [('KYWD', pack_fo4_record('KYWD', fid, 0, pack_subrecord('TNAM', struct.pack('<I', 1))))
                 for fid in kws.values()]
    bare = ('WEAP', pack_fo4_record('WEAP', UNARMED_HUMAN, 0,
                                    pack_subrecord('KWDA', struct.pack('<2I', 0x2405E, 0x5240E))))
    fo4 = _plugin(kywd_recs + [bare])
    derived, added = [], []

    class _Writer:
        def derive_formid(self, site, key):
            derived.append((site, key))
            return 0x01000900 + len(derived)

        def add_record(self, sig, raw):
            added.append((sig, raw))

    class _FakeClips:
        def add(self, old, own, spec):
            return {'idle': spec.cls}

    builder = SimpleNamespace(writer=_Writer(), fo4=fo4, keywords=kws, built=False,
                              counts=collections.Counter(), export_dir=mod)
    anims = MeleeAnims(builder, SimpleNamespace(gun_clips=lambda: None))
    anims._clips = _FakeClips()
    assert anims.keywords(_rec(2), {b'KWDA': struct.pack('<I', 0xEB4A2)}) == {} and not derived and not added
    anims.keywords(_rec(1, 255), {b'KWDA': struct.pack('<I', 0x23465)})
    assert derived[0] == (KEYWORD_SITE, ANIMS)
    anims._write_bare_unarmed()
    assert not [raw for sig, raw in added if sig == 'WEAP']
    builder.export_dir = game
    anims._write_bare_unarmed()
    weaps = [raw for sig, raw in added if sig == 'WEAP']
    assert len(weaps) == 1
    assert struct.unpack_from('<I', weaps[0], 12)[0] == UNARMED_HUMAN
    ids = struct.unpack('<2I', first_sub(weaps[0][24:], b'KWDA'))
    assert ids[0] == anims.own['AnimsUnarmed'] and ids[1] == 0x5240E
    builder.built = True
    anims._write_bare_unarmed()
    assert len([raw for sig, raw in added if sig == 'WEAP']) == 1


def test_traded_replaces_target_keyword_in_place():
    """traded() swaps old for own in matching entries and drops others."""
    entries = [{'target': [1, 2], 'paths': ['a']}, {'target': [3], 'paths': ['b']}]
    assert traded(entries, 2, 99) == [{'target': [1, 99], 'paths': ['a']}]
    assert sum(1 for _ in walk(_plugin([]), b'KYWD')) == 0


def _clip(frames: int, **bones) -> DecodedClip:
    """A clip of `frames`, each of `bones` a track whose x counts up from the number given."""
    times = np.arange(frames) / 30.0
    tracks = [BoneTrack(bone=b, translations=np.array([(x + f, 0.0, 0.0) for f in range(frames)]))
              for b, x in bones.items()]
    return DecodedClip(name='c', duration=float(times[-1]), cycle_type=2, frequency=1.0, times=times, tracks=tracks)


def test_a_swing_without_fingers_keeps_the_aims_grip():
    """A bone only the aim keys is held at the aim's first pose; the swing's own bones and both sources stay."""
    clip, aim = _clip(4, Hand=10), _clip(2, Hand=50, Finger=7)
    made = {t.bone: t for t in over_aim(clip, aim).tracks}
    assert made['Hand'] is clip.tracks[0] and len(clip.tracks) == 1
    assert made['Finger'].translations[:, 0].tolist() == [7, 7, 7, 7] and made['Finger'].rotations is None
    assert len(aim.tracks[1].translations) == 2


def test_an_entrys_new_file_lists_are_written_in_the_data_folder(tmp_path):
    """The template entry's AnimTextData files again under the new folder list's id, our clip in our folder."""
    vanilla, ours = 'Actors\\Character\\Animations\\1HM', SPEC_1HM.folder(0)
    files = [(5, ['3', '1', '5', '2', f'{vanilla}\\AttackA.hkx', f'{vanilla}\\Other.hkx'])]
    clips = GunClips.__new__(GunClips)
    clips.data_dir, clips.added, clips.resolved = tmp_path, [], lambda entry: files
    entry = {'flags': b'\0' * 4, 'paths': [vanilla], 'graph': 'Actors\\Character\\Behaviors\\Melee.hkx', 'target': [1]}
    MC.MeleeClips(clips)._add_entry(entry, SPEC_1HM, {MC.perspective(entry): {'attacka': ours}})
    (listed,) = (tmp_path / 'Meshes' / 'AnimTextData' / 'AnimationFileData').iterdir()
    lines = listed.read_text().splitlines()
    assert lines[2] == listed.stem and lines[4:] == [f'{ours}\\AttackA.hkx', f'{vanilla}\\Other.hkx']
    assert clips.added[0]['paths'] == [ours, vanilla]


def _written(path, frames: int):
    """A still one-bone clip of `frames` at 30 fps, written to `path`; the path."""
    track = TrackData(translations=[[0.0] * 3] * frames, rotations=[[0.0, 0.0, 0.0, 1.0]] * frames, scales=[[1.0] * 3] * frames)
    write_fo4_animation(str(path), AnimationData(duration=(frames - 1) / 30, num_frames=frames, num_tracks=1,
                                                 bone_names=['Root'], tracks=[track], original_skeleton_name='Root'))
    return path


def test_a_clip_travels_as_the_vanilla_clip_it_was_made_over(tmp_path):
    """travel_as() copies the root motion by share of the clip's length: ours may have another frame count."""
    vanilla, ours = _written(tmp_path / 'v.hkx', 3), _written(tmp_path / 'o.hkx', 5)
    patch_motion(vanilla, [(0.0, 0.0, 0.0, 0.0), (0.0, 100.0, 0.0, 0.0), (0.0, 240.0, 0.0, 1.5)])
    travel_as(ours, vanilla.read_bytes())
    samples = motion(ours.read_bytes()).samples
    assert [s[1] for s in samples] == [0.0, 50.0, 100.0, 170.0, 240.0] and samples[-1][3] == 1.5


@pytest.mark.parametrize('camera, travelled, body', [(None, 90.0, 0.0), ((0, 'Camera'), 0.0, 90.0)])
def test_a_swing_carries_its_actor_by_root_motion_in_third_person(tmp_path, monkeypatch, camera, travelled, body):
    """What FNV's Bip01 travels leaves the body for the clip's root motion; first person's clips have none."""
    clip = _clip(4, Hand=0)
    clip.tracks.append(BoneTrack(bone='Bip01', translations=np.array([(0.0, 30.0 * f, 0.0) for f in range(4)])))
    seen = []

    def retarget(moved):
        """The body as far as Bip01 still carries it."""
        seen.append(next((float(np.ptp(t.translations[:, 1])) for t in moved.tracks if t.bone == 'Bip01'), 0.0))
        still = np.zeros((4, 3))
        return DecodedClip(name='c', duration=0.1, cycle_type=2, frequency=1.0, times=clip.times, text_keys=[],
                           tracks=[BoneTrack(bone='COM', translations=still, rotations=np.tile([1.0, 0, 0, 0], (4, 1)))])

    rig = SimpleNamespace(view=SimpleNamespace(camera=camera), dst=SimpleNamespace(names=['COM'], index={'COM': 0}),
                          pose={'COM': ((0.0,) * 3, (1.0, 0.0, 0.0, 0.0), 1.0)}, retarget=retarget)
    monkeypatch.setattr(MC, 'decoded', lambda path: [clip])
    monkeypatch.setattr(MC, 'animation', lambda raw: SimpleNamespace(annotations=[], duration=0.1))
    for name in ('share_twist', 'fill_from', 'continuous'):
        monkeypatch.setattr(MC, name, lambda *args: None)
    samples = motion(MC.swing(rig, tmp_path / 'a.kf', tmp_path / 'b.kf', b'', tmp_path / 'out.hkx')).samples
    assert (float(samples[-1][1]), seen) == (travelled, [body])
